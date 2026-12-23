# Video Production Architecture

## Production graph

```mermaid
flowchart LR
  TOP[Topic] --> PLAN[Editorial plan + profile/format]
  PLAN --> DOS[Reviewed dossier + evidence]
  DOS --> SCRIPT[Versioned structured script]
  SCRIPT --> SCENE[Scene/shot plans + visual references]
  SCENE --> ASSET[Selected asset versions + rights]
  SCRIPT --> NARR[Narration + alignment]
  SCENE --> COMP[Timeline composition revision]
  ASSET --> COMP
  NARR --> COMP
  MUSIC[Music / SFX] --> COMP
  SUB[Subtitle cues] --> COMP
  COMP --> RENDER[FFmpeg render job]
  RENDER --> TECH[Technical QC]
  RENDER --> EDIT[Editorial review bundle]
  TECH --> PKG[Publishing package]
  EDIT --> PKG
  PKG --> APPROVE[Human approval]
```

Each stage consumes immutable revisions and produces a new artifact/revision. Changes to script timing, assets, rights, or composition invalidate downstream render/QC/package approval as defined by dependency hashes.

## Subject-aware editorial production

Format selection uses a rules-plus-human decision record, not a single opaque classifier:

1. Resolve subject category and profile; allow human correction for auto-discovery classification.
2. Score candidate formats against subject fit, available evidence, audience promise, desired duration, access to visual material, risk/sensitivity, and channel voice.
3. Reject formats whose minimum evidence or rights requirements cannot be met. Present top candidates and rationale; human selects or overrides.
4. Build a format-specific outline/section grammar and evidence plan.
5. Require fact/evidence/uncertainty, opinion, criticism and recommendation labels to survive through script, visual plan and QC.

| Subject | Likely format | Editorial rules |
|---|---|---|
The rows below are **format-policy examples**, not application branches or a closed taxonomy. Store formats as versioned definitions (section grammar, eligibility predicates/tags, evidence requirements, opinion/recommendation rules and rubric configuration). New formats/categories are registered as data/configuration and evaluated by a generic rules engine; application code must not contain `if anime`, `if technology`, or `if history` editorial logic.

| Example subject tag | Example format definition | Example policy configuration |
|---|---|---|
| `media_review` | Review / criticism | Separate plot facts from interpretation; optional spoiler scope; anchor criticism in cited observations; avoid unsupported intent claims; recommendations state criteria and subjectivity. |
| `technology_analysis` | Explainer / teardown / evaluation | Date/version/market scope specifications; distinguish vendor claims, measurements and benchmarks; disclose method and limitations; recommendations require explicit criteria/trade-offs. |
| `science` | Mechanism explainer / evidence review | Distinguish consensus, hypothesis, model and uncertainty; cite research; prohibit causal certainty unsupported by evidence; label illustrative visualizations. |
| `history` | Investigative narrative / documentary | Source event/date/quotation; label reconstruction and contested interpretation; distinguish primary and secondary evidence; do not present dramatization as archival fact. |
| `product_evaluation` | Evaluation / comparison | Declare criteria, conditions, sample/version, conflicts, limitations and date/market; distinguish measured observation from preference. |

## Visual acquisition and consistency

### Scene-level plan

Every scene has an intent, narration/evidence association, start/end or duration constraint, visual hierarchy, required labels, continuity keys and a strategy chosen from:

- AI-generated video (native clip output with generated duration/frames, not a still-image FFmpeg filter);
- AI-generated still image with optional deterministic motion treatment;
- licensed footage/photo/archive;
- user-provided/original capture;
- original motion graphics, maps, charts, titles or diagrams;
- mixed coverage with explicitly cleared elements.

SVG is not the primary visual engine. Use raster/video assets and native deterministic graphics as appropriate; motion graphics are one asset class among many. No asset category gets preference merely because it is easier to automate.

### References and consistency

Visual references identify character, object, location, style or continuity attributes and are versioned. Scene planning records which references may inform which provider/model and whether reference input is allowed under the asset/provider terms. A consistency pack contains approved traits, palette, framing, prohibited changes, continuity images and scene-specific variance. A generated result is compared/reviewed against the pack; failed consistency produces a new version, never silent mutation.

### Rights/provenance gates

For each source and derivative, record: owner/source URL, acquisition date, license/terms, commercial use, territory/term, attribution, edits/derivatives, release status, provider/model terms where generated, reference inputs, restrictions, reviewer and clearance result. Statuses should distinguish `unverified`, `pending_review`, `cleared`, `restricted`, `expired`, `rejected`, and `not_applicable`. `source_url` alone is not a license. A visual may be used for research reference without clearance for publication. Scene readiness checks clearance against planned destination and use.

Regeneration creates a new `GenerationRequest` and `AssetVersion`; preserve prior outputs, prompts/hashes, costs, rights snapshots and rejection reason. Replacing one asset does not automatically change the source or license record of other derivatives.

## Timeline model

Use a versioned timeline schema serialized to validated JSON for render interchange, with normalized database rows for composition, tracks and clips. It must support multiple simultaneously active video lanes and multiple audio lanes; a one-video/one-audio concat list is insufficient. The schema version is mandatory and render worker rejects unknown versions. Timeline time should use integer ticks or rational frame/sample units plus seconds only at API edges, avoiding cumulative floating-point drift.

### Track and clip types

- **Video:** source asset/version, media in/out, timeline start/duration, scale/crop/position, opacity, z-order, speed, color transform and transition.
- **Narration:** voice asset/version, alignment/word timings, gain, fades, ducking sidechain and channel layout.
- **Music:** licensed/generated/original source, in/out, loop/crossfade, gain automation, ducking and attribution.
- **SFX:** point/region placement, gain/pan, fades, sync cue and source/rights.
- **Motion graphics:** image/video/transparent source, template/version, text/data inputs, animation/keyframes and safe-area constraints.
- **Subtitles:** timed cue references with language/style; burn-in is optional and separately exported caption files remain available.
- **Transitions:** duration/type/parameters constrained to overlap available media; transition behavior is deterministic and part of the manifest. Represent transitions between clips on a lane and cross-track transitions/overlays through explicit composition/effect nodes.
- **Color/adjustment:** defined ordering and parameters, applied consistently; preserve source and render color metadata.

Tracks have explicit ordering, enabled/mute state, gain/opacity, language, and mix/compositing rules. Every clip links to a scene and source asset version where possible. Composition has canvas dimensions, aspect ratio, frame rate, timebase, color space, sample rate, channel layout, loudness target, output codec/profile, and safe margins. Store render command/version and filter graph hash in `MediaJob.result_metadata`/render manifest for reproducibility.

### Rendering

FFmpeg/FFprobe remains the backend for deterministic composition, audio mix, scaling, transitions, subtitles, color filters, encoding and probing where appropriate. A composition compiler validates timeline data and emits a safe argument array/filter graph; never interpolate user text into a shell command. Add a render plan/dry-run manifest before executing. The worker uses current lease protocol and atomic output publication, writes to staging, validates output, then publishes an immutable checksum-addressed render.

Long or complex graphs may be rendered in scene chunks, then assembled with explicit timebase/audio policy. Chunking is an optimization only after exact continuity/audio behavior is tested. Preserve source assets and never overwrite final approved outputs.

## Quality system

### Technical render QC

- FFprobe can read output; expected duration tolerance, dimensions, frame rate, codecs, pixel format, sample rate/channels and stream presence match the package profile.
- No missing/offline assets, blank/frozen sections beyond allowed thresholds, black-frame anomalies, unintended silence, clipping, channel mismatch or subtitle timing overflow.
- Audio loudness/true peak within configured targets; music/narration balance and peak ceiling checked.
- Render hash, manifest hash and all source asset checksums recorded; output storage verified.
- Subtitle structure/timing valid; captions and thumbnail/metadata assets exist where required.

### Documentary workflow validation

- Workflow transitions have required approved input revisions and actors; invalid transitions and stale hashes are blocked.
- Dossier/source/evidence links, script version, scene plan and selected asset versions form a complete provenance chain.
- Factual language is backed by evidence or explicitly qualified; opinions/recommendations stay typed as such; unresolved rights and budget authorization blockers prevent render-ready.
- Final approval attaches to the exact render/package revision and is invalidated by relevant changes.

### Editorial and visual-quality checks (separate review)

- Claim coverage: scripted factual statements link to dossier evidence or are marked uncertainty/opinion; unsupported factual assertions block or require explicit reviewer disposition.
- Contradiction/uncertainty: contested evidence, unresolved source conflicts and stale sources are represented correctly; generated narration does not overstate.
- Structure/pacing: hook, promise, section progression, recap/ending, runtime and repetition reviewed against chosen format.
- Visual relevance and accessibility: visual plan supports spoken point, map/chart labels are legible, sensitive imagery and reconstructions are marked, alt/context for key information is available. A human visually reviews representative/full output; workflow/technical pass does not imply visual quality.
- Rights/credits: every published asset is cleared for target use, attribution/disclosures are included, generated content terms are recorded.
- Editorial rubric outputs findings with severity and timecode; machine checks are triage, not truth certification.

Quality evaluations are immutable and tied to render/composition/script/dossier revision hashes. Blockers must be resolved or explicitly waived by an authorized human with rationale. Final approval remains a separate action.

## Publishing package and human gate

Package binds the exact render and includes title, description, chapters, tags, thumbnail, language, captions, credits, source disclosure, AI-content disclosures where required by current platform policy, visibility/schedule and rights manifest. Future YouTube adapter should upload only an approved package, use resumable/idempotent uploads, store platform id/status and never publish automatically without human approval. Any metadata or render change after approval invalidates approval. The first milestone can export a local package bundle without calling YouTube APIs.

## Silphium pilot fit

The draft markdown contains an 8–10 minute target, but that is contradicted by the production package's actual media and must be treated as stale. `storage/audio/silphium-scenes/manifest.json` totals 225.747982 seconds across seven scenes; `storage/production/silphium-production-notes.md` states approximately 225.75 seconds and says not to pad; `storage/production/silphium-shotlist.json` repeats `runtime_seconds: 225.747982`; and the full narration WAV is the source. The existing opening render is 56.4 seconds only. Use the actual scene manifest as timing source for the current workflow fixture; a longer target requires a new approved script/narration version. Materials distinguish licensed, in-house, pending-review and research-reference-only items and caution against depicting hypotheses as fact. This architecture does not authorize editing/replacing assets or narration; unresolved rights require human disposition.
