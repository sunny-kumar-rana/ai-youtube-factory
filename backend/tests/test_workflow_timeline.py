from app.api.routes.workflow import _validate_timeline


def test_timeline_accepts_multiple_tracks_and_timed_layers():
    manifest = {
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": 0, "duration": 12, "path": "assets/scene.mp4"}]},
            {"type": "video", "clips": [{"start": 4, "duration": 3, "path": "assets/inset.png", "x": 100, "y": 100}]},
            {"type": "narration", "clips": [{"start": 0, "duration": 12, "path": "audio/narration.wav"}]},
            {"type": "music", "clips": [{"start": 0, "duration": 12, "path": "audio/music.wav", "gain": 0.15}]},
            {"type": "subtitle", "clips": [{"start": 1.2, "duration": 2.4, "text": "A timed subtitle"}]},
        ],
    }

    assert _validate_timeline(manifest) == []


def test_timeline_rejects_missing_media_and_invalid_timing():
    manifest = {
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": -1, "duration": 0, "path": ""}]},
        ],
    }

    findings = _validate_timeline(manifest)
    assert any("invalid clip timing" in finding for finding in findings)
    assert any("missing a relative storage path" in finding for finding in findings)


def test_timeline_requires_target_long_form_canvas():
    manifest = {"width": 1280, "height": 720, "frame_rate": 24, "tracks": []}

    findings = _validate_timeline(manifest)
    assert "Output canvas must be 1920x1080" in findings
    assert "Output frame rate must be 30" in findings
    assert "At least one timeline track is required" in findings


def test_timeline_reports_malformed_json_values_as_validation_findings():
    manifest = {
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": "soon", "duration": 2, "path": "scene.mp4"}]},
            {"type": "subtitle", "clips": [{"start": 0, "duration": 2, "text": ""}]},
        ],
    }

    findings = _validate_timeline(manifest)
    assert "Track 0 has invalid clip timing" in findings
    assert "Track 1 subtitle text is empty" in findings


def test_timeline_accepts_color_filters_and_narration_driven_music_ducking():
    manifest = {
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": 0, "duration": 8, "path": "scene.mp4", "brightness": 0.05, "contrast": 1.1, "saturation": 0.9, "fade_in_seconds": 0.5}]},
            {"type": "narration", "clips": [{"start": 0, "duration": 8, "path": "voice.wav"}]},
            {"type": "music", "ducking": {"enabled": True, "threshold": 0.03, "ratio": 8, "attack_ms": 20, "release_ms": 250}, "clips": [{"start": 0, "duration": 8, "path": "music.wav"}]},
        ],
    }

    assert _validate_timeline(manifest) == []


def test_timeline_rejects_unsafe_color_and_ducking_values():
    manifest = {
        "width": 1920,
        "height": 1080,
        "frame_rate": 30,
        "tracks": [
            {"type": "video", "clips": [{"start": 0, "duration": 8, "path": "scene.mp4", "saturation": 4}]},
            {"type": "music", "ducking": {"enabled": True}, "clips": [{"start": 0, "duration": 8, "path": "music.wav"}]},
        ],
    }

    findings = _validate_timeline(manifest)
    assert "Track 0 saturation must be between 0 and 3" in findings
    assert "Track 1 music ducking requires narration clips" in findings
