import test from 'node:test';
import assert from 'node:assert/strict';
import { validateTimelineManifest } from './timeline.js';

test('accepts multitrack video, narration, music, overlays and subtitles', () => {
  const findings = validateTimelineManifest({
    width: 1920,
    height: 1080,
    frame_rate: 30,
    tracks: [
      { type: 'video', clips: [{ start: 0, duration: 12, path: 'media/scene.mp4' }] },
      { type: 'overlay', clips: [{ start: 2, duration: 4, path: 'media/diagram.png' }] },
      { type: 'narration', clips: [{ start: 0, duration: 12, path: 'audio/narration.wav' }] },
      { type: 'music', clips: [{ start: 0, duration: 12, path: 'audio/music.wav' }] },
      { type: 'subtitle', clips: [{ start: 1, duration: 2, text: 'A subtitle' }] },
    ],
  });
  assert.deepEqual(findings, []);
});

test('reports invalid media paths and clip timing', () => {
  const findings = validateTimelineManifest({ width: 1920, height: 1080, frame_rate: 30, tracks: [{ type: 'video', clips: [{ start: -1, duration: 0 }] }] });
  assert.ok(findings.includes('Track 0 has invalid clip timing'));
  assert.ok(findings.includes('Track 0 clip is missing a relative storage path'));
});

test('rejects unsupported camera movement choices', () => {
  const findings = validateTimelineManifest({
    width: 1920,
    height: 1080,
    frame_rate: 30,
    tracks: [{ type: 'video', clips: [{ start: 0, duration: 5, path: 'scene.mp4', motion: 'spin' }] }],
  });
  assert.ok(findings.includes('Track 0 clip has unsupported camera movement'));
});

test('accepts valid color processing and narration-driven music ducking', () => {
  const findings = validateTimelineManifest({
    width: 1920,
    height: 1080,
    frame_rate: 30,
    tracks: [
      { type: 'video', clips: [{ start: 0, duration: 8, path: 'scene.mp4', brightness: 0.05, contrast: 1.1, saturation: 0.9, fade_in_seconds: 0.5 }] },
      { type: 'narration', clips: [{ start: 0, duration: 8, path: 'voice.wav' }] },
      { type: 'music', ducking: { enabled: true, threshold: 0.03, ratio: 8, attack_ms: 20, release_ms: 250 }, clips: [{ start: 0, duration: 8, path: 'music.wav' }] },
    ],
  });
  assert.deepEqual(findings, []);
});

test('rejects invalid color processing and ducking without narration', () => {
  const findings = validateTimelineManifest({
    width: 1920,
    height: 1080,
    frame_rate: 30,
    tracks: [
      { type: 'video', clips: [{ start: 0, duration: 8, path: 'scene.mp4', saturation: 5 }] },
      { type: 'music', ducking: { enabled: true }, clips: [{ start: 0, duration: 8, path: 'music.wav' }] },
    ],
  });
  assert.ok(findings.includes('Track 0 saturation must be between 0 and 3'));
  assert.ok(findings.includes('Track 1 music ducking requires narration clips'));
});
