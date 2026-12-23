from app.services.editorial_qc import scene_visual_findings


def test_scene_visual_coverage_checks_selected_assets_and_reports_gaps():
    scenes = [
        {"position": 0, "start_seconds": 0, "duration_seconds": 10, "selected_asset_path": "assets/a.png"},
        {"position": 1, "start_seconds": 10, "duration_seconds": 10, "selected_asset_path": "assets/b.png"},
    ]
    tracks = [{"type": "video", "clips": [
        {"start": 0, "duration": 8, "path": "assets/a.png"},
        {"start": 9, "duration": 10, "path": "assets/b.png"},
    ]}]

    findings = scene_visual_findings(scenes, tracks)

    coverage = next(item for item in findings if item["check"] == "scene_visual_coverage")
    gaps = next(item for item in findings if item["check"] == "timeline_visual_gaps")
    assert coverage["passed"] is True
    assert gaps["passed"] is False
    assert gaps["gaps"] == [
        {"start_seconds": 8.0, "end_seconds": 9.0, "duration_seconds": 1.0},
        {"start_seconds": 19.0, "end_seconds": 20.0, "duration_seconds": 1.0},
    ]


def test_overlapping_clips_do_not_double_count_scene_coverage():
    scenes = [{"position": 0, "start_seconds": 0, "duration_seconds": 10, "selected_asset_path": None}]
    tracks = [{"type": "video", "clips": [
        {"start": 0, "duration": 3, "path": "assets/a.png"},
        {"start": 0, "duration": 3, "path": "assets/b.png"},
    ]}]

    finding = scene_visual_findings(scenes, tracks)[0]

    assert finding["passed"] is False
    assert finding["unmatched_scenes"][0]["covered_seconds"] == 3


def test_asset_mismatch_is_not_counted_as_scene_coverage():
    scenes = [{"position": 0, "start_seconds": 0, "duration_seconds": 8, "selected_asset_path": "assets/expected.png"}]
    tracks = [{"type": "video", "clips": [{"start": 0, "duration": 8, "path": "assets/other.png"}]}]

    finding = scene_visual_findings(scenes, tracks)[0]

    assert finding["passed"] is False
