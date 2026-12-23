"""Search and import suitably licensed media from Wikimedia Commons."""

import html
import json
import mimetypes
import re
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

from app.services.storage_paths import resolve_output_path

API_URL = "https://commons.wikimedia.org/w/api.php"
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".webm"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp", "video/mp4", "video/webm"}


def _request_json(params: dict[str, str]) -> dict:
    url = f"{API_URL}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": "AIYouTubeFactory/1.0 (licensed-media import)", "Accept": "application/json"})
    with urlopen(request, timeout=20) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Wikimedia Commons returned an oversized response")
    return json.loads(data)


def _metadata_value(metadata: dict, name: str) -> str:
    value = metadata.get(name, {})
    return html.unescape(re.sub(r"<[^>]*>", " ", str(value.get("value", "")))).strip()


def _commercially_reusable_license(short_name: str) -> bool:
    normalized = re.sub(r"\s+", " ", short_name.strip()).casefold()
    if "noncommercial" in normalized or "-nc" in normalized or "no derivatives" in normalized or "-nd" in normalized or "share alike" in normalized or "-sa" in normalized:
        return False
    return normalized in {"cc0", "cc0 1.0", "public domain"} or bool(re.fullmatch(r"cc by(?: [1-4](?:\.0)?(?: [a-z]{2})?)?", normalized))


def _file_record(page: dict) -> dict | None:
    infos = page.get("imageinfo") or []
    if not infos:
        return None
    info = infos[0]
    mime = str(info.get("mime", "")).lower()
    if mime not in ALLOWED_MIME_TYPES:
        return None
    metadata = info.get("extmetadata") or {}
    license_name = _metadata_value(metadata, "LicenseShortName")
    license_url = _metadata_value(metadata, "LicenseUrl")
    artist = _metadata_value(metadata, "Artist") or _metadata_value(metadata, "Credit")
    description = _metadata_value(metadata, "ImageDescription")
    title = str(page.get("title", ""))
    file_page_url = "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":_()')!,.-")
    media_url = info.get("url") if mime.startswith("video/") else info.get("thumburl", info.get("url"))
    if not title or not media_url:
        return None
    return {
        "title": title,
        "description": description[:2000],
        "mime_type": mime,
        "media_type": "footage" if mime.startswith("video/") else "image",
        "preview_url": info.get("thumburl") if mime.startswith("video/") else media_url,
        "file_page_url": file_page_url,
        "license_type": license_name,
        "license_url": license_url or file_page_url,
        "attribution": artist,
        "auto_import_allowed": _commercially_reusable_license(license_name),
        "license_review_required": True,
    }


def search_commons(query: str, limit: int = 10) -> list[dict]:
    query = query.strip()
    if len(query) < 2:
        raise ValueError("Search text must contain at least two characters")
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": str(max(1, min(limit, 20))),
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": "1920",
    }
    pages = _request_json(params).get("query", {}).get("pages", [])
    return [record for page in pages if (record := _file_record(page)) is not None]


def import_commons_file(file_title: str, output_relative: str) -> dict:
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "titles": file_title,
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": "1920",
    }
    pages = _request_json(params).get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        raise ValueError("Commons file was not found")
    record = _file_record(pages[0])
    if not record or not record["auto_import_allowed"]:
        raise ValueError("File has no supported reuse licence; import was refused")
    media_url = (pages[0].get("imageinfo") or [{}])[0].get("url") if record["media_type"] == "footage" else (pages[0].get("imageinfo") or [{}])[0].get("thumburl") or (pages[0].get("imageinfo") or [{}])[0].get("url")
    parsed = urlparse(str(media_url))
    if parsed.scheme != "https" or parsed.hostname != "upload.wikimedia.org":
        raise ValueError("Commons returned a media URL outside upload.wikimedia.org")
    extension = Path(parsed.path).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("This Commons media format is not supported for import")
    output_relative = f"{output_relative}{extension}"
    output = resolve_output_path(output_relative)
    request = Request(str(media_url), headers={"User-Agent": "AIYouTubeFactory/1.0 (licensed-media import)"})
    total = 0
    try:
        with urlopen(request, timeout=45) as response, output.open("xb") as target:
            if urlparse(response.geturl()).hostname != "upload.wikimedia.org":
                raise ValueError("Commons redirected media outside upload.wikimedia.org")
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_DOWNLOAD_BYTES:
                raise ValueError("Commons media exceeds the 100 MB import limit")
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise ValueError("Commons media exceeds the 100 MB import limit")
                target.write(chunk)
    except Exception:
        output.unlink(missing_ok=True)
        raise
    if total == 0:
        output.unlink(missing_ok=True)
        raise ValueError("Commons returned an empty media file")
    imported_mime = mimetypes.guess_type(output_relative)[0] or record["mime_type"]
    return {**record, "mime_type": imported_mime, "storage_path": output_relative, "file_size_bytes": total}
