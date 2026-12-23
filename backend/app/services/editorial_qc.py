"""Deterministic editorial coverage measurements for human review."""


def scene_visual_findings(scenes: list[dict], tracks: list[dict], gap_tolerance_seconds: float = 0.5) -> list[dict]:
    clips = [
        clip
        for track in tracks
        if isinstance(track, dict)
        if track.get("type") in {"video", "overlay"}
        for clip in track.get("clips", [])
        if isinstance(clip, dict)
        and isinstance(clip.get("start"), (int, float))
        and isinstance(clip.get("duration"), (int, float))
        and clip["duration"] > 0
    ]
    unmatched = []
    for scene in scenes:
        scene_start = float(scene["start_seconds"])
        scene_end = scene_start + float(scene["duration_seconds"])
        required_path = scene.get("selected_asset_path")
        overlaps = []
        for clip in clips:
            clip_start = float(clip["start"])
            clip_end = clip_start + float(clip["duration"])
            overlap = max(0.0, min(scene_end, clip_end) - max(scene_start, clip_start))
            if overlap and (required_path is None or clip.get("path") == required_path):
                overlaps.append((max(scene_start, clip_start), min(scene_end, clip_end)))
        covered = 0.0
        covered_end = scene_start
        for start, end in sorted(overlaps):
            covered += max(0.0, end - max(start, covered_end))
            covered_end = max(covered_end, end)
        if covered < float(scene["duration_seconds"]) * 0.5:
            unmatched.append({"position": scene.get("position"), "covered_seconds": round(covered, 3), "planned_seconds": float(scene["duration_seconds"])})

    timeline_duration = max(
        max((float(clip["start"]) + float(clip["duration"]) for track in tracks if isinstance(track, dict) for clip in track.get("clips", []) if isinstance(clip, dict) and isinstance(clip.get("start"), (int, float)) and isinstance(clip.get("duration"), (int, float)) and clip["duration"] > 0), default=0.0),
        max((float(scene["start_seconds"]) + float(scene["duration_seconds"]) for scene in scenes), default=0.0),
    )
    intervals = sorted((float(clip["start"]), float(clip["start"]) + float(clip["duration"])) for clip in clips)
    gaps = []
    cursor = 0.0
    for start, end in intervals:
        if start - cursor > gap_tolerance_seconds:
            gaps.append({"start_seconds": round(cursor, 3), "end_seconds": round(start, 3), "duration_seconds": round(start - cursor, 3)})
        cursor = max(cursor, end)
    if timeline_duration - cursor > gap_tolerance_seconds:
        gaps.append({"start_seconds": round(cursor, 3), "end_seconds": round(timeline_duration, 3), "duration_seconds": round(timeline_duration - cursor, 3)})
    long_scenes = [{"position": scene.get("position"), "duration_seconds": float(scene["duration_seconds"])} for scene in scenes if float(scene["duration_seconds"]) > 30]
    return [
        {"check": "scene_visual_coverage", "passed": not unmatched, "severity": "blocking" if unmatched else "info", "unmatched_scenes": unmatched, "planned_scene_count": len(scenes)},
        {"check": "timeline_visual_gaps", "passed": not gaps, "severity": "review", "gaps": gaps, "tolerance_seconds": gap_tolerance_seconds},
        {"check": "long_scene_pacing", "passed": not long_scenes, "severity": "review", "scenes_over_30_seconds": long_scenes},
    ]
