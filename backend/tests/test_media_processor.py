import hashlib
import json
import subprocess

import pytest

from app.core.config import settings
from app.services.media_processor import (
    process_media_job,
)


@pytest.fixture
def media_storage(tmp_path, monkeypatch):
    root = tmp_path / "storage"
    root.mkdir()

    source = root / "footage" / "sample.mp4"
    source.parent.mkdir()
    source.write_bytes(b"sample media content")

    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    return root, source


def test_checksum_job(media_storage):
    _root, source = media_storage

    result = process_media_job(
        "checksum",
        "footage/sample.mp4",
        None,
    )

    expected = hashlib.sha256(source.read_bytes()).hexdigest()

    assert result["checksum_sha256"] == expected
    assert result["file_size_bytes"] == source.stat().st_size


def test_metadata_extraction(media_storage, monkeypatch):
    _root, _source = media_storage

    probe_data = {
        "format": {
            "duration": "12.5",
            "format_name": "mov,mp4",
        },
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30/1",
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
    }

    monkeypatch.setattr(
        "app.services.media_processor._run_command",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        ),
    )

    result = process_media_job(
        "metadata_extraction",
        "footage/sample.mp4",
        None,
    )

    assert result["duration_seconds"] == 12.5
    assert result["width"] == 1920
    assert result["height"] == 1080
    assert result["video_codec"] == "h264"
    assert result["audio_codec"] == "aac"
    assert result["mime_type"] == "video/mp4"
    assert result["sample_rate"] == 48000
    assert result["audio_channels"] == 2


def test_metadata_extraction_respects_config(media_storage, monkeypatch):
    _root, _source = media_storage

    probe_data = {
        "format": {"duration": "5"},
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1280,
                "height": 720,
                "avg_frame_rate": "25/1",
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "44100",
                "channels": 2,
            },
        ],
    }

    monkeypatch.setattr(
        "app.services.media_processor._run_command",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        ),
    )

    result = process_media_job(
        "metadata_extraction",
        "footage/sample.mp4",
        None,
        {"extract_video": False, "extract_audio": True},
    )

    assert "width" not in result
    assert "video_codec" not in result
    assert result["audio_codec"] == "aac"


def test_audio_processing_builds_safe_command(media_storage, monkeypatch):
    root, _source = media_storage
    captured = {}

    def fake_run(command, timeout):
        captured["command"] = command
        captured["timeout"] = timeout

        output = root / "audio" / "converted.wav"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"converted audio")

        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr(
        "app.services.media_processor._run_command",
        fake_run,
    )

    result = process_media_job(
        "audio_processing",
        "footage/sample.mp4",
        "audio/converted.wav",
        {"operation": "convert", "output_format": "wav"},
    )

    command = captured["command"]

    assert command[0] == "ffmpeg"
    assert "-i" in command
    assert "shell" not in command
    assert result["output_format"] == "wav"
    assert result["output_size_bytes"] == len(b"converted audio")


def test_audio_processing_uses_defaults_when_config_is_omitted(
    media_storage, monkeypatch
):
    root, _source = media_storage

    def fake_run(command, timeout):
        output = root / "audio" / "normalized.wav"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"normalized audio")
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr("app.services.media_processor._run_command", fake_run)

    result = process_media_job(
        "audio_processing",
        "footage/sample.mp4",
        "audio/normalized.wav",
    )

    assert result["output_format"] == "wav"


def test_video_processing_builds_safe_command(media_storage, monkeypatch):
    root, _source = media_storage
    captured = {}

    def fake_run(command, timeout):
        captured["command"] = command
        output = root / "video" / "processed.mp4"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"processed video")
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr("app.services.media_processor._run_command", fake_run)

    result = process_media_job(
        "video_processing",
        "footage/sample.mp4",
        "video/processed.mp4",
        {"operation": "resize", "output_format": "mp4", "resolution": "720p"},
    )

    assert captured["command"][0] == "ffmpeg"
    assert "-vf" in captured["command"]
    assert result["output_format"] == "mp4"
    assert result["resolution"] == "720p"


def test_video_processing_uses_defaults_when_config_is_omitted(
    media_storage, monkeypatch
):
    root, _source = media_storage

    def fake_run(command, timeout):
        output = root / "video" / "default.mp4"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"default video")
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr("app.services.media_processor._run_command", fake_run)

    result = process_media_job(
        "video_processing",
        "footage/sample.mp4",
        "video/default.mp4",
    )

    assert result["output_format"] == "mp4"
    assert result["resolution"] is None


def test_reject_unsupported_job_type(media_storage):
    with pytest.raises(ValueError, match="Unsupported media job type"):
        process_media_job(
            "unknown_operation",
            "footage/sample.mp4",
            None,
        )


def test_reject_missing_output_path(media_storage):
    with pytest.raises(ValueError, match="requires an output_path"):
        process_media_job(
            "video_processing",
            "footage/sample.mp4",
            None,
            {"operation": "convert", "output_format": "mp4"},
        )


def test_reject_unsupported_audio_operation(media_storage):
    with pytest.raises(ValueError, match="Unsupported audio operation"):
        process_media_job(
            "audio_processing",
            "footage/sample.mp4",
            "audio/output.wav",
            {"operation": "invalid", "output_format": "wav"},
        )


def test_ffmpeg_failure_is_propagated(media_storage, monkeypatch):
    def failed_command(command, timeout):
        raise subprocess.CalledProcessError(
            returncode=1,
            cmd=command,
            stderr="FFmpeg processing failed",
        )

    monkeypatch.setattr(
        "app.services.media_processor._run_command",
        failed_command,
    )

    with pytest.raises(subprocess.CalledProcessError):
        process_media_job(
            "audio_processing",
            "footage/sample.mp4",
            "audio/output.wav",
            {"operation": "convert", "output_format": "wav"},
        )
