import shutil
import subprocess

import pytest

from app.core.config import settings
from app.services.timeline_renderer import render_timeline


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg and FFprobe are required")
def test_timeline_renders_color_processed_video_with_ducked_music(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    storage.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", storage)
    (storage / "assets").mkdir()
    (storage / "audio").mkdir()
    subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", "color=c=0x24343a:s=640x360:r=30", "-t", "2", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(storage / "assets/scene.mp4"),
    ], check=True, capture_output=True, timeout=30, shell=False)
    for name, frequency in (("voice", 440), ("music", 880)):
        subprocess.run([
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", f"sine=frequency={frequency}:sample_rate=48000", "-t", "2", "-c:a", "pcm_s16le",
            str(storage / f"audio/{name}.wav"),
        ], check=True, capture_output=True, timeout=30, shell=False)

    result = render_timeline({
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": 0, "duration": 2, "path": "assets/scene.mp4", "brightness": 0.03, "contrast": 1.05}]},
            {"type": "narration", "clips": [{"start": 0, "duration": 2, "path": "audio/voice.wav"}]},
            {"type": "music", "ducking": {"enabled": True, "threshold": 0.03, "ratio": 8, "attack_ms": 20, "release_ms": 250}, "clips": [{"start": 0, "duration": 2, "path": "audio/music.wav", "gain": 0.3}]},
        ],
    }, "media_jobs/final.mp4", preset="ultrafast")

    assert result["output_path"] == "media_jobs/final.mp4"
    assert result["width"] == 1920
    assert result["height"] == 1080
    assert result["video_codec"] == "h264"
    assert result["audio_codec"] == "aac"
    assert (storage / "media_jobs/final.mp4").is_file()
