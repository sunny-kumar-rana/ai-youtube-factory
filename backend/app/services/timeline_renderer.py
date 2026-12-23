"""Compile a validated scene timeline into a deterministic FFmpeg MP4 render."""

import json
import subprocess
import uuid
from pathlib import Path

from app.services.storage_paths import resolve_input_path, resolve_output_path


def _escape_filter_path(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _srt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    whole_seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{milliseconds:03}"


def render_timeline(manifest: dict, output_relative: str, *, preset: str = "medium") -> dict:
    width = int(manifest.get("width", 1920))
    height = int(manifest.get("height", 1080))
    fps = int(manifest.get("frame_rate", 30))
    if (width, height, fps) != (1920, 1080, 30):
        raise ValueError("Timeline render requires 1920x1080 at 30 FPS")
    tracks = manifest.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise ValueError("Timeline requires tracks")

    clips = []
    subtitle_entries = []
    for track in tracks:
        kind = track.get("type")
        for clip in track.get("clips", []):
            start = float(clip["start"])
            duration = float(clip["duration"])
            if start < 0 or duration <= 0:
                raise ValueError("Timeline clip timing is invalid")
            if kind == "subtitle":
                subtitle_entries.append((start, duration, str(clip.get("text", ""))))
            else:
                source = resolve_input_path(str(clip["path"]))
                clips.append((track, clip, source))
    timeline_duration = max((float(c["start"]) + float(c["duration"]) for t in tracks for c in t.get("clips", [])), default=0)
    if timeline_duration <= 0 or timeline_duration > 4 * 3600:
        raise ValueError("Timeline duration must be between 0 and 4 hours")

    args = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-t", str(timeline_duration), "-i", f"color=c=black:s={width}x{height}:r={fps}"]
    clip_inputs = []
    for track, clip, source in clips:
        media_in = max(0, float(clip.get("media_in", 0)))
        if source.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            args.extend(["-loop", "1", "-t", str(clip["duration"]), "-i", str(source)])
        else:
            args.extend(["-ss", str(media_in), "-t", str(clip["duration"]), "-i", str(source)])
        clip_inputs.append((track, clip, source, len(clip_inputs) + 1))

    graph = []
    current_video = "basev"
    graph.append(f"[0:v]setpts=PTS-STARTPTS,format=rgba[{current_video}]")
    audio_groups: dict[int, dict] = {}
    for index, (track, clip, source, input_index) in enumerate(clip_inputs):
        kind = track["type"]
        start = float(clip["start"])
        duration = float(clip["duration"])
        transition = min(float(clip.get("transition_seconds", 0)), duration / 2)
        if kind in {"video", "overlay"}:
            label = f"v{index}"
            motion = clip.get("motion", "static")
            motion_filter = ""
            frame_count = max(1, round(duration * fps))
            if motion == "slow_zoom_in":
                motion_filter = f",zoompan=z='min(1+on/{frame_count * 9},1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
            elif motion == "slow_zoom_out":
                motion_filter = f",zoompan=z='max(1.12-on/{frame_count * 9},1)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
            elif motion == "pan_left":
                motion_filter = f",zoompan=z=1.08:x='(iw-iw/zoom)*(1-on/{frame_count})':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
            elif motion == "pan_right":
                motion_filter = f",zoompan=z=1.08:x='(iw-iw/zoom)*on/{frame_count}':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
            brightness = float(clip.get("brightness", 0))
            contrast = float(clip.get("contrast", 1))
            saturation = float(clip.get("saturation", 1))
            color_filter = f",eq=brightness={brightness}:contrast={contrast}:saturation={saturation}" if (brightness, contrast, saturation) != (0, 1, 1) else ""
            fade_in = min(float(clip.get("fade_in_seconds", transition)), duration / 2)
            fade_out = min(float(clip.get("fade_out_seconds", transition)), duration / 2)
            fade_filter = f",fade=t=in:st={start}:d={fade_in}:alpha=1" if fade_in else ""
            if fade_out:
                fade_filter += f",fade=t=out:st={start + duration - fade_out}:d={fade_out}:alpha=1"
            graph.append(f"[{input_index}:v]trim=duration={duration},fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2{color_filter}{motion_filter},setpts=PTS-STARTPTS+{start}/TB,format=rgba{fade_filter}[{label}]")
            next_video = f"mixv{index}"
            x, y = int(clip.get("x", 0)), int(clip.get("y", 0))
            graph.append(f"[{current_video}][{label}]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:shortest=0[{next_video}]")
            current_video = next_video
        elif kind in {"audio", "narration", "music", "sfx"}:
            label = f"a{index}"
            gain = max(0, min(4, float(clip.get("gain", 1))))
            delay = round(start * 1000)
            graph.append(f"[{input_index}:a]atrim=duration={duration},asetpts=PTS-STARTPTS,volume={gain},adelay={delay}|{delay}[{label}]")
            group_key = id(track)
            if group_key not in audio_groups:
                audio_groups[group_key] = {"track": track, "labels": []}
            audio_groups[group_key]["labels"].append(f"[{label}]")
    buses = []
    for group_index, group in enumerate(audio_groups.values()):
        bus = f"abus{group_index}"
        labels = group["labels"]
        mixer = f"amix=inputs={len(labels)}:duration=longest:normalize=0" if len(labels) > 1 else "anull"
        graph.append("".join(labels) + f"{mixer},apad=whole_dur={timeline_duration}[{bus}]")
        group["bus"] = bus
        buses.append(group)
    narration_buses = [group["bus"] for group in buses if group["track"].get("type") == "narration"]
    music_groups = [group for group in buses if group["track"].get("type") == "music" and group["track"].get("ducking", {}).get("enabled")]
    if len(narration_buses) > 1:
        graph.append("".join(f"[{bus}]" for bus in narration_buses) + f"amix=inputs={len(narration_buses)}:duration=longest:normalize=0[narration_combined]")
        narration_bus = "narration_combined"
    else:
        narration_bus = narration_buses[0] if narration_buses else None
    narration_final = narration_bus
    sidechain_labels = []
    if narration_bus and music_groups:
        labels = ["narration_final", *[f"narration_side{index}" for index in range(len(music_groups))]]
        graph.append(f"[{narration_bus}]asplit={len(labels)}" + "".join(f"[{label}]" for label in labels))
        narration_final = labels[0]
        sidechain_labels = labels[1:]
    final_audio_buses = [narration_final] if narration_final else []
    for group_index, group in enumerate(buses):
        kind = group["track"].get("type")
        if kind == "narration":
            continue
        bus = group["bus"]
        ducking = group["track"].get("ducking", {})
        if kind == "music" and ducking.get("enabled") and sidechain_labels:
            ducked = f"ducked{group_index}"
            threshold = float(ducking.get("threshold", 0.03))
            ratio = float(ducking.get("ratio", 8))
            attack = float(ducking.get("attack_ms", 20))
            release = float(ducking.get("release_ms", 250))
            sidechain_label = sidechain_labels.pop(0)
            graph.append(f"[{bus}][{sidechain_label}]sidechaincompress=threshold={threshold}:ratio={ratio}:attack={attack}:release={release}[{ducked}]")
            final_audio_buses.append(ducked)
        else:
            final_audio_buses.append(bus)
    if final_audio_buses:
        graph.append("".join(f"[{bus}]" for bus in final_audio_buses) + f"amix=inputs={len(final_audio_buses)}:duration=longest:normalize=0,apad=whole_dur={timeline_duration}[outa]")
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={timeline_duration}[outa]")
    video_filter = f"[{current_video}]format=yuv420p[outv]"

    subtitle_relative = None
    if subtitle_entries:
        subtitle_relative = f"media_jobs/timeline-{uuid.uuid4().hex}.srt"
        subtitle_path = resolve_output_path(subtitle_relative)
        subtitle_path.write_text("\n\n".join(f"{i}\n{_srt_time(start)} --> {_srt_time(start + duration)}\n{text}" for i, (start, duration, text) in enumerate(subtitle_entries, 1)), encoding="utf-8")
        video_filter = f"[{current_video}]subtitles='{_escape_filter_path(str(subtitle_path))}',format=yuv420p[outv]"
    graph.append(video_filter)
    args.extend(["-filter_complex", ";".join(graph), "-map", "[outv]", "-map", "[outa]", "-t", str(timeline_duration), "-r", str(fps), "-c:v", "libx264", "-preset", preset, "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"])
    output = resolve_output_path(output_relative)
    args.append(str(output))
    try:
        subprocess.run(args, check=True, capture_output=True, text=True, timeout=max(600, int(timeline_duration * 8)), shell=False)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"FFmpeg timeline render failed: {exc.stderr[-4000:]}") from exc
    probe_command = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(output)]
    probe = subprocess.run(probe_command, check=True, capture_output=True, text=True, timeout=120, shell=False)
    metadata = json.loads(probe.stdout)
    return {"output_path": output_relative, "size_bytes": output.stat().st_size, "duration_seconds": float(metadata["format"]["duration"]), "width": width, "height": height, "frame_rate": fps, "video_codec": "h264", "audio_codec": "aac"}
