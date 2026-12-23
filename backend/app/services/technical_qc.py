"""Technical media measurements used by the render review gate."""

import json
import re
import subprocess
from pathlib import Path


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=timeout, shell=False)


def _intervals(log: str, start_marker: str, end_marker: str, duration_marker: str) -> list[dict[str, float]]:
    starts = re.findall(rf"{start_marker}:\s*(-?\d+(?:\.\d+)?)", log)
    ends = re.findall(rf"{end_marker}:\s*(-?\d+(?:\.\d+)?)", log)
    durations = re.findall(rf"{duration_marker}:\s*(\d+(?:\.\d+)?)", log)
    result = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else None
        duration = durations[index] if index < len(durations) else None
        result.append({"start_seconds": float(start), "end_seconds": float(end) if end is not None else None, "duration_seconds": float(duration) if duration is not None else None})
    return result


def _probe(path: Path) -> dict:
    result = _run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], 120)
    return json.loads(result.stdout)


def _video_events(path: Path, timeout: int, duration: float) -> tuple[list[dict[str, float]], list[dict[str, float]]]:
    result = _run([
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path),
        "-vf", "blackdetect=d=1:pix_th=0.10,freezedetect=n=-60dB:d=2",
        "-an", "-f", "null", "-",
    ], timeout)
    black = _intervals(result.stderr, "black_start", "black_end", "black_duration")
    frozen = _intervals(result.stderr, "freeze_start", "freeze_end", "freeze_duration")
    # FFmpeg emits freeze_start but omits freeze_duration when the freeze
    # persists through EOF, so close that interval against the probed duration.
    for event in frozen:
        if event["duration_seconds"] is None:
            event["duration_seconds"] = max(0.0, duration - event["start_seconds"])
            event["end_seconds"] = duration
    return black, frozen


def _audio_levels(path: Path, timeout: int) -> dict[str, float | None]:
    result = _run([
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path),
        "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-",
    ], timeout)
    integrated = re.findall(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS", result.stderr)
    peak = re.findall(r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", result.stderr)
    return {
        "integrated_lufs": float(integrated[-1]) if integrated else None,
        "peak_dbfs": float(peak[-1]) if peak else None,
    }


def technical_findings(path: Path, manifest: dict, expected_width: int, expected_height: int, expected_fps: int) -> tuple[dict, list[dict], bool]:
    info = _probe(path)
    streams = info.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    format_duration = float(info.get("format", {}).get("duration", 0))
    timeout = int(min(1800, max(120, format_duration * 2)))
    checks = {
        "video_stream": video is not None,
        "audio_stream": audio is not None,
        "resolution": bool(video and video.get("width") == expected_width and video.get("height") == expected_height),
        "frame_rate": bool(video and video.get("avg_frame_rate") == f"{expected_fps}/1"),
        "h264": bool(video and video.get("codec_name") == "h264"),
        "aac": bool(audio and audio.get("codec_name") == "aac"),
        "nonempty_file": path.is_file() and path.stat().st_size > 0,
    }
    findings = [{"check": name, "passed": passed, "severity": "blocking"} for name, passed in checks.items()]
    if video:
        black, frozen = _video_events(path, timeout, format_duration)
        concerning_black = [event for event in black if (event["duration_seconds"] or 0) >= 2]
        concerning_frozen = [event for event in frozen if (event["duration_seconds"] or 0) >= 5]
        findings.append({"check": "black_frames", "passed": not concerning_black, "severity": "review", "intervals": concerning_black, "detection_threshold_seconds": 2})
        findings.append({"check": "frozen_frames", "passed": not concerning_frozen, "severity": "review", "intervals": concerning_frozen, "detection_threshold_seconds": 5})
    audio_video_sync = None
    if video and audio:
        video_duration = _read_duration(video.get("duration"), format_duration)
        audio_duration = _read_duration(audio.get("duration"), format_duration)
        audio_video_sync = {"video_seconds": video_duration, "audio_seconds": audio_duration, "difference_seconds": round(abs(video_duration - audio_duration), 3)}
        findings.append({"check": "audio_video_duration", "passed": audio_video_sync["difference_seconds"] <= max(0.25, 1 / expected_fps), "severity": "review", **audio_video_sync})
        levels = _audio_levels(path, timeout)
        loudness_ok = levels["integrated_lufs"] is not None and -24 <= levels["integrated_lufs"] <= -12
        peak_ok = levels["peak_dbfs"] is not None and levels["peak_dbfs"] <= -1
        findings.append({"check": "integrated_loudness", "passed": loudness_ok, "severity": "review", "target_lufs_range": [-24, -12], "value_lufs": levels["integrated_lufs"]})
        findings.append({"check": "audio_peak", "passed": peak_ok, "severity": "review", "maximum_dbfs": -1, "value_dbfs": levels["peak_dbfs"]})
    duration = format_duration
    subtitle_clips = [clip for track in manifest.get("tracks", []) if track.get("type") == "subtitle" for clip in track.get("clips", [])]
    invalid_subtitles = [clip for clip in subtitle_clips if not isinstance(clip.get("text"), str) or not clip["text"].strip() or float(clip.get("start", 0)) + float(clip.get("duration", 0)) > duration + 1 / expected_fps]
    findings.append({"check": "subtitle_timing", "passed": not invalid_subtitles, "severity": "review", "subtitle_count": len(subtitle_clips), "invalid_count": len(invalid_subtitles)})
    blocking_passed = all(check["passed"] for check in findings if check.get("severity") == "blocking")
    return info, findings, blocking_passed


def _read_duration(value: object, fallback: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return fallback
    return parsed if parsed >= 0 else fallback
