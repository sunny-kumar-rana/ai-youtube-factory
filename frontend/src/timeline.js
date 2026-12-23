export function validateTimelineManifest(manifest) {
  const findings = [];
  if (manifest.width !== 1920 || manifest.height !== 1080) findings.push('Output canvas must be 1920x1080');
  if (manifest.frame_rate !== 30) findings.push('Output frame rate must be 30');
  if (!Array.isArray(manifest.tracks) || manifest.tracks.length === 0) return [...findings, 'At least one timeline track is required'];
  const types = new Set(['video', 'audio', 'narration', 'music', 'sfx', 'overlay', 'subtitle']);
  manifest.tracks.forEach((track, index) => {
    if (!types.has(track.type)) findings.push(`Track ${index} has unsupported type`);
    if (!Array.isArray(track.clips)) {
      findings.push(`Track ${index} clips must be a list`);
      return;
    }
    track.clips.forEach(clip => {
      if (!Number.isFinite(clip.start) || clip.start < 0 || !Number.isFinite(clip.duration) || clip.duration <= 0) findings.push(`Track ${index} has invalid clip timing`);
      if (track.type !== 'subtitle' && (!clip.path || typeof clip.path !== 'string')) findings.push(`Track ${index} clip is missing a relative storage path`);
      if (track.type === 'subtitle' && !String(clip.text || '').trim()) findings.push(`Track ${index} subtitle is empty`);
      if (clip.motion && !['static', 'slow_zoom_in', 'slow_zoom_out', 'pan_left', 'pan_right'].includes(clip.motion)) findings.push(`Track ${index} clip has unsupported camera movement`);
      for (const field of ['fade_in_seconds', 'fade_out_seconds', 'brightness', 'contrast', 'saturation']) {
        const value = clip[field];
        if (value !== undefined && !Number.isFinite(value)) findings.push(`Track ${index} clip has invalid ${field}`);
        else if (['fade_in_seconds', 'fade_out_seconds'].includes(field) && value !== undefined && (value < 0 || value > 30)) findings.push(`Track ${index} ${field} must be between 0 and 30 seconds`);
        else if (field === 'brightness' && value !== undefined && (value < -1 || value > 1)) findings.push(`Track ${index} brightness must be between -1 and 1`);
        else if (field === 'contrast' && value !== undefined && (value < 0 || value > 2)) findings.push(`Track ${index} contrast must be between 0 and 2`);
        else if (field === 'saturation' && value !== undefined && (value < 0 || value > 3)) findings.push(`Track ${index} saturation must be between 0 and 3`);
      }
    });
    if (track.ducking !== undefined) {
      if (track.type !== 'music' || !track.ducking || typeof track.ducking !== 'object' || Array.isArray(track.ducking)) findings.push(`Track ${index} ducking must be an object on a music track`);
      else {
        if (track.ducking.enabled !== undefined && typeof track.ducking.enabled !== 'boolean') findings.push(`Track ${index} ducking enabled must be boolean`);
        for (const [field, low, high] of [['threshold', 0.001, 1], ['ratio', 1, 20], ['attack_ms', 1, 5000], ['release_ms', 1, 10000]]) {
          const value = track.ducking[field];
          if (value !== undefined && (!Number.isFinite(value) || value < low || value > high)) findings.push(`Track ${index} ducking ${field} must be between ${low} and ${high}`);
        }
        if (track.ducking.enabled !== false && !manifest.tracks.some(candidate => candidate.type === 'narration' && Array.isArray(candidate.clips) && candidate.clips.length > 0)) findings.push(`Track ${index} music ducking requires narration clips`);
      }
    }
  });
  return findings;
}
