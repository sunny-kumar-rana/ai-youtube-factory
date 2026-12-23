import hashlib
import json
import mimetypes
import subprocess
from pathlib import Path
from typing import Any

from app.schemas.media_job import materialize_media_job_config
from app.services.storage_paths import (
    resolve_input_path,
    resolve_output_path,
)
from app.services.timeline_renderer import render_timeline

FFPROBE_TIMEOUT = 120
FFMPEG_TIMEOUT = 3600
CHUNK_SIZE = 1024 * 1024


def _run_command(
    command: list[str],
    timeout: int,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
        shell=False,
    )


def _require_output_path(path: str | None) -> Path:
    if not path:
        raise ValueError("This job requires an output_path")

    return resolve_output_path(path)


def _probe_media(input_path: Path) -> dict[str, Any]:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(input_path),
    ]

    result = _run_command(command, FFPROBE_TIMEOUT)
    return json.loads(result.stdout)


def _extract_metadata(
    input_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    probe = _probe_media(input_path)

    streams = probe.get("streams", [])
    format_data = probe.get("format", {})

    video = next(
        (stream for stream in streams if stream.get("codec_type") == "video"),
        None,
    )
    audio = next(
        (stream for stream in streams if stream.get("codec_type") == "audio"),
        None,
    )

    metadata: dict[str, Any] = {
        "file_size_bytes": input_path.stat().st_size,
        "duration_seconds": (
            float(format_data["duration"])
            if format_data.get("duration")
            else None
        ),
        "format_name": format_data.get("format_name"),
        "mime_type": _infer_mime_type(input_path, format_data.get("format_name")),
    }

    if config.get("extract_video", True) and video:
        frame_rate = video.get("avg_frame_rate")

        if frame_rate and frame_rate != "0/0":
            numerator, denominator = frame_rate.split("/")
            frame_rate_value = (
                round(float(numerator) / float(denominator), 3)
                if float(denominator) != 0
                else None
            )
        else:
            frame_rate_value = None

        metadata.update(
            {
                "width": video.get("width"),
                "height": video.get("height"),
                "frame_rate": frame_rate_value,
                "video_codec": video.get("codec_name"),
            }
        )

    if config.get("extract_audio", True) and audio:
        metadata.update(
            {
                "audio_codec": audio.get("codec_name"),
                "sample_rate": (
                    int(audio["sample_rate"])
                    if audio.get("sample_rate")
                    else None
                ),
                "audio_channels": audio.get("channels"),
            }
        )

    return metadata


def _infer_mime_type(input_path: Path, format_name: str | None) -> str | None:
    mime_type, _ = mimetypes.guess_type(input_path.name)
    if mime_type:
        return mime_type

    format_mimes = {
        "matroska,webm": "video/webm",
        "webm": "video/webm",
        "mov,mp4,m4a,3gp,3g2,mj2": "video/mp4",
        "mp3": "audio/mpeg",
        "wav": "audio/wav",
        "flac": "audio/flac",
    }
    return format_mimes.get(format_name or "")


def _calculate_checksum(input_path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()

    with input_path.open("rb") as media_file:
        while chunk := media_file.read(CHUNK_SIZE):
            digest.update(chunk)

    return {
        "checksum_sha256": digest.hexdigest(),
        "file_size_bytes": input_path.stat().st_size,
    }


def _process_audio(
    input_path: Path,
    output_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    operation = config.get("operation")
    output_format = config.get("output_format", "wav")

    command = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-vn",
    ]

    if operation == "normalize":
        command.extend(["-af", "loudnorm"])

    elif operation != "convert":
        raise ValueError(f"Unsupported audio operation: {operation}")

    codec_options = {
        "wav": ["-c:a", "pcm_s16le"],
        "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
        "flac": ["-c:a", "flac"],
    }

    if output_format not in codec_options:
        raise ValueError(f"Unsupported audio format: {output_format}")

    command.extend(codec_options[output_format])
    command.append(str(output_path))

    _run_command(command, FFMPEG_TIMEOUT)

    return {
        "output_path": str(output_path),
        "output_size_bytes": output_path.stat().st_size,
        "output_format": output_format,
    }


def _video_scale_filter(resolution: str) -> str:
    dimensions = {
        "720p": (1280, 720),
        "1080p": (1920, 1080),
    }

    if resolution not in dimensions:
        raise ValueError(f"Unsupported resolution: {resolution}")

    width, height = dimensions[resolution]

    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    )


def _process_video(
    input_path: Path,
    output_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    operation = config.get("operation")
    output_format = config.get("output_format", "mp4")
    resolution = config.get("resolution", "1080p")

    command = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(input_path),
    ]

    if operation == "resize":
        command.extend(["-vf", _video_scale_filter(resolution)])
    elif operation != "convert":
        raise ValueError(f"Unsupported video operation: {operation}")

    if output_format == "mp4":
        command.extend(["-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart"])
    elif output_format == "webm":
        command.extend(["-c:v", "libvpx-vp9", "-c:a", "libopus"])
    else:
        raise ValueError(f"Unsupported video format: {output_format}")

    command.append(str(output_path))
    _run_command(command, FFMPEG_TIMEOUT)

    return {
        "output_path": str(output_path),
        "output_size_bytes": output_path.stat().st_size,
        "output_format": output_format,
        "resolution": resolution if operation == "resize" else None,
    }


def _generate_thumbnail(
    input_path: Path,
    output_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    timestamp = float(config.get("timestamp_seconds", 0))
    width = int(config.get("width", 1280))
    height = int(config.get("height", 720))

    command = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        str(timestamp),
        "-i",
        str(input_path),
        "-frames:v",
        "1",
        "-vf",
        (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
        ),
        "-q:v",
        "2",
        str(output_path),
    ]

    _run_command(command, FFMPEG_TIMEOUT)

    return {
        "output_path": str(output_path),
        "output_size_bytes": output_path.stat().st_size,
        "width": width,
        "height": height,
    }


def _render_video(
    input_path: Path,
    output_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    resolution = config.get("resolution", "1080p")
    frame_rate = int(config.get("frame_rate", 30))
    preset = config.get("preset", "medium")

    command = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-vf",
        _video_scale_filter(resolution),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        "20",
        "-r",
        str(frame_rate),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    _run_command(command, FFMPEG_TIMEOUT)

    return {
        "output_path": str(output_path),
        "output_size_bytes": output_path.stat().st_size,
        "resolution": resolution,
        "frame_rate": frame_rate,
        "codec": "h264",
    }


def process_media_job(
    job_type: str,
    input_path: str | None,
    output_path: str | None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a supported media job and return its result metadata."""
    supported_types = {
        "metadata_extraction",
        "checksum",
        "audio_processing",
        "video_processing",
        "thumbnail_generation",
        "video_render",
        "timeline_render",
    }

    if job_type not in supported_types:
        raise ValueError(f"Unsupported media job type: {job_type}")

    config = materialize_media_job_config(job_type, config)
    if job_type == "timeline_render":
        destination = _require_output_path(output_path)
        return render_timeline(config["manifest"], str(destination.relative_to(destination.parents[1])), preset=config.get("preset", "medium"))
    if input_path is None:
        raise ValueError(f"Job {job_type} requires an input path")
    source = resolve_input_path(input_path)

    if job_type == "metadata_extraction":
        return _extract_metadata(source, config)

    if job_type == "checksum":
        return _calculate_checksum(source)

    destination = _require_output_path(output_path)

    if job_type == "audio_processing":
        return _process_audio(source, destination, config)

    if job_type == "video_processing":
        return _process_video(source, destination, config)

    if job_type == "thumbnail_generation":
        return _generate_thumbnail(source, destination, config)

    if job_type == "video_render":
        return _render_video(source, destination, config)

    raise ValueError(f"Unsupported media job type: {job_type}")
