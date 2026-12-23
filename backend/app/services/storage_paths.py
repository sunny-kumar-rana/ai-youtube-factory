import os
from pathlib import Path
from uuid import UUID

from app.core.config import settings


def _relative_path(path: str) -> Path:
    if not path or not path.strip():
        raise ValueError("Storage path cannot be empty")

    relative = Path(path)

    if relative.is_absolute():
        raise ValueError("Absolute storage paths are not allowed")

    if ".." in relative.parts:
        raise ValueError("Storage path traversal is not allowed")

    if not relative.parts or relative == Path("."):
        raise ValueError("Invalid storage path")

    return relative


def _storage_root() -> Path:
    # A clean checkout has no ignored storage directory yet. Create only the
    # configured root; individual input/output paths remain validated below.
    settings.STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    root = settings.STORAGE_ROOT.resolve(strict=True)

    if not root.is_dir():
        raise ValueError("Storage root is not a directory")

    return root


def resolve_input_path(path: str) -> Path:
    """Resolve an existing regular file inside the storage root."""
    root = _storage_root()
    relative = _relative_path(path)

    candidate = root

    for part in relative.parts:
        candidate = candidate / part

        if candidate.is_symlink():
            raise ValueError("Symlinks are not allowed in storage paths")

    resolved = candidate.resolve(strict=True)

    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Storage path escapes storage root") from exc

    if not resolved.is_file():
        raise ValueError("Storage input must be a regular file")

    return resolved


def resolve_output_path(path: str) -> Path:
    """Create and resolve an output location inside the storage root."""
    root = _storage_root()
    relative = _relative_path(path)

    parent = root

    for part in relative.parts[:-1]:
        parent = parent / part

        if parent.is_symlink():
            raise ValueError("Symlinks are not allowed in storage paths")

        parent.mkdir(exist_ok=True)

        resolved_parent = parent.resolve(strict=True)

        try:
            resolved_parent.relative_to(root)
        except ValueError as exc:
            raise ValueError("Output path escapes storage root") from exc

        parent = resolved_parent

    output = parent / relative.parts[-1]

    if output.is_symlink():
        raise ValueError("Output file cannot be a symlink")

    try:
        output.parent.resolve(strict=True).relative_to(root)
    except ValueError as exc:
        raise ValueError("Output path escapes storage root") from exc

    return output


OUTPUT_EXTENSIONS = {
    "audio_processing": {
        "default": ".wav",
        "wav": ".wav",
        "mp3": ".mp3",
        "flac": ".flac",
    },
    "video_processing": {
        "default": ".mp4",
        "mp4": ".mp4",
        "webm": ".webm",
    },
    "thumbnail_generation": {"default": ".jpg"},
    "video_render": {"default": ".mp4"},
    "timeline_render": {"default": ".mp4"},
}


def generate_output_path(
    job_id: UUID,
    job_type: str,
    config: dict | None = None,
    requested_path: str | None = None,
    attempt: int | None = None,
) -> str | None:
    """Return a relative, non-existing output path inside STORAGE_ROOT."""
    if job_type not in OUTPUT_EXTENSIONS:
        return None

    config = config or {}
    if requested_path:
        candidate = _relative_path(requested_path)
    else:
        extension = OUTPUT_EXTENSIONS[job_type].get(
            config.get("output_format"),
            OUTPUT_EXTENSIONS[job_type]["default"],
        )
        suffix = f".retry-{attempt}" if attempt is not None else ""
        candidate = Path("media_jobs") / f"{job_id}{suffix}{extension}"

    output = resolve_output_path(str(candidate))
    if output.exists():
        raise FileExistsError(f"Output path already exists: {candidate}")

    return candidate.as_posix()


def _files_have_same_content(first: Path, second: Path) -> bool:
    if first.stat().st_size != second.stat().st_size:
        return False

    with first.open("rb") as first_file, second.open("rb") as second_file:
        while first_chunk := first_file.read(1024 * 1024):
            if first_chunk != second_file.read(len(first_chunk)):
                return False

    return True


def publish_output_file(temp_path: str, final_path: str) -> Path:
    """Atomically publish a temporary file without overwriting an existing file.

    If the destination was published before a database commit failed, an
    identical destination is treated as already published and is reused.
    """
    source = resolve_input_path(temp_path)
    destination = resolve_output_path(final_path)

    if source == destination:
        raise ValueError("Temporary and final output paths must differ")

    try:
        # Hard-link creation is atomic and fails if the destination already exists.
        # Both paths are inside the same storage filesystem.
        os.link(source, destination, follow_symlinks=False)
    except FileExistsError:
        if not _files_have_same_content(source, destination):
            raise

    # The final filename is now available. Removing the temporary name is cleanup.
    try:
        source.unlink()
    except OSError:
        pass

    return destination
