import subprocess

from app.services import technical_qc


def test_technical_qc_reports_black_freeze_loudness_and_sync_reviews(tmp_path, monkeypatch):
    media = tmp_path / "render.mp4"
    media.write_bytes(b"fixture")
    monkeypatch.setattr(technical_qc, "_probe", lambda _path: {
        "format": {"duration": "20.0"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "avg_frame_rate": "30/1", "duration": "20"},
            {"codec_type": "audio", "codec_name": "aac", "duration": "20"},
        ],
    })
    monkeypatch.setattr(technical_qc, "_video_events", lambda *_args: (
        [{"start_seconds": 3, "end_seconds": 6, "duration_seconds": 3}],
        [{"start_seconds": 10, "end_seconds": 16, "duration_seconds": 6}],
    ))
    monkeypatch.setattr(technical_qc, "_audio_levels", lambda *_args: {"integrated_lufs": -8.0, "peak_dbfs": -0.2})

    _info, findings, passed = technical_qc.technical_findings(media, {"tracks": []}, 1920, 1080, 30)

    assert passed is True
    assert {finding["check"] for finding in findings} >= {
        "black_frames", "frozen_frames", "integrated_loudness", "audio_peak", "audio_video_duration", "subtitle_timing"
    }
    assert next(item for item in findings if item["check"] == "black_frames")["passed"] is False
    assert next(item for item in findings if item["check"] == "frozen_frames")["passed"] is False


def test_technical_qc_detects_subtitle_outside_render_duration(tmp_path, monkeypatch):
    media = tmp_path / "render.mp4"
    media.write_bytes(b"fixture")
    monkeypatch.setattr(technical_qc, "_probe", lambda _path: {
        "format": {"duration": "5"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "avg_frame_rate": "30/1"},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    })
    monkeypatch.setattr(technical_qc, "_video_events", lambda *_args: ([], []))
    monkeypatch.setattr(technical_qc, "_audio_levels", lambda *_args: {"integrated_lufs": -18.0, "peak_dbfs": -2.0})

    _info, findings, _passed = technical_qc.technical_findings(media, {
        "tracks": [{"type": "subtitle", "clips": [{"start": 4, "duration": 3, "text": "Late caption"}]}]
    }, 1920, 1080, 30)

    subtitle = next(item for item in findings if item["check"] == "subtitle_timing")
    assert subtitle["passed"] is False
    assert subtitle["invalid_count"] == 1


def test_eof_frozen_interval_ends_at_probed_duration(tmp_path, monkeypatch):
    media = tmp_path / "render.mp4"
    monkeypatch.setattr(technical_qc, "_run", lambda *_args: subprocess.CompletedProcess(
        args=[], returncode=0, stdout="", stderr="lavfi.freezedetect.freeze_start: 2.5"
    ))

    _black, frozen = technical_qc._video_events(media, 30, 8.0)

    assert frozen == [{"start_seconds": 2.5, "end_seconds": 8.0, "duration_seconds": 5.5}]


def test_ebu_r128_parser_reads_integrated_loudness_and_peak(tmp_path, monkeypatch):
    media = tmp_path / "render.mp4"
    monkeypatch.setattr(technical_qc, "_run", lambda *_args: subprocess.CompletedProcess(
        args=[], returncode=0, stdout="", stderr="Integrated loudness:\n I: -15.3 LUFS\nTrue peak:\n Peak: -1.2 dBFS"
    ))

    assert technical_qc._audio_levels(media, 30) == {"integrated_lufs": -15.3, "peak_dbfs": -1.2}
