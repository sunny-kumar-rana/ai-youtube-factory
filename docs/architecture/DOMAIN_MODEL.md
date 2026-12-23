# Domain Model

## Design principles

- Extend the existing `Project`, `Episode`, `Topic`, `ResearchSource`, `ResearchClaim`, `ResearchDossier`, `Script`, `Asset`, `Approval`, `ProductionTask`, and `MediaJob` concepts; do not duplicate them under new names.
- Keep durable business entities relational and typed. JSON is appropriate for provider-native payload snapshots, flexible rubric details, and timeline/render manifests, but not as the only storage for evidence, versions, rights, or spend.
- Use UUID primary keys, UTC timestamps, explicit state values, optimistic revision/hash checks, and soft archival where records are evidence or financial history.
- Treat large media as storage objects with checksums; rows contain references and metadata.

## Relationship overview

```mermaid
erDiagram
  PROJECT ||--o{ CONTENT_PROFILE : configures
  PROJECT ||--o{ TOPIC : receives
  PROJECT ||--o{ EPISODE : produces
  TOPIC ||--o{ EDITORIAL_PLAN : considered_by
  EDITORIAL_FORMAT ||--o{ EDITORIAL_PLAN : selects
  CONTENT_PROFILE ||--o{ EDITORIAL_PLAN : constrains
  EDITORIAL_PLAN ||--o| EPISODE : realizes
  TOPIC ||--o{ RESEARCH_DOSSIER_VERSION : researched_as
  RESEARCH_DOSSIER_VERSION ||--o{ EVIDENCE_ITEM : contains
  RESEARCH_SOURCE ||--o{ EVIDENCE_SOURCE_LINK : cited_by
  EVIDENCE_ITEM ||--o{ EVIDENCE_SOURCE_LINK : grounded_in
  EPISODE ||--o{ SCRIPT_VERSION : has
  SCRIPT_VERSION ||--o{ SCRIPT_SECTION : contains
  SCRIPT_SECTION ||--o{ SCENE_PLAN : visualized_by
  SCENE_PLAN ||--o{ SCENE_ASSET_LINK : uses
  ASSET ||--o{ ASSET_VERSION : stored_as
  ASSET_VERSION ||--o{ SCENE_ASSET_LINK : selected
  SCENE_PLAN ||--o{ VISUAL_REFERENCE_LINK : guided_by
  AI_PROVIDER ||--o{ PROVIDER_CAPABILITY : advertises
  EPISODE ||--o{ GENERATION_REQUEST : requests
  GENERATION_REQUEST ||--o{ GENERATION_RESULT : yields
  GENERATION_RESULT }o--|| ASSET_VERSION : materializes
  EPISODE ||--o{ PRODUCTION_BUDGET : governed_by
  PRODUCTION_BUDGET ||--o{ COST_LEDGER_ENTRY : records
  EPISODE ||--o{ TIMELINE_COMPOSITION : edited_as
  TIMELINE_COMPOSITION ||--o{ TIMELINE_TRACK : contains
  TIMELINE_TRACK ||--o{ TIMELINE_CLIP : orders
  TIMELINE_COMPOSITION ||--o{ QUALITY_EVALUATION : checked_by
  EPISODE ||--o{ PUBLISHING_PACKAGE : packaged_as
  PUBLISHING_PACKAGE ||--o{ APPROVAL : requires
```

`Topic` and `Episode` remain separate: topic is an intake/discovery candidate, while episode is a production unit. `EditorialPlan` is the explicit bridge and records the chosen profile, format, promise, length, and decision rationale.

## Entity catalogue

### Retained entities and extensions

| Entity | Retain/extend | Proposed responsibilities / key fields |
|---|---|---|
| `Project` | Retain | Channel/program container, current fields plus default locale, timezone, publishing destination reference and default policy. Never store provider secrets here. |
| `Topic` | Retain | Candidate from automatic or manual intake. Add `project_id` (or profile scope), `intake_kind`, submitted-by, normalized category/subject tags, source provenance records, and optional selected editorial plan. Keep dedupe key and heuristic score. |
| `TopicScore` | Retain | Version scoring runs and scorer id/config; retain existing score as legacy/current projection. Record evidence and rationale; do not assert market popularity from saturation heuristic. |
| `Episode` | Retain | Production record linked to `EditorialPlan`; add lifecycle revision and effective profile/format snapshot. Keep current slug/title/target duration. |
| `ResearchSource` | Retain | Bibliographic/source identity, source type, retrieval/access times, extracted text hash and licensing/access restrictions. Permit topic and episode use via evidence links. Avoid copying the whole source for each episode. |
| `ResearchClaim` | Extend | Make it an `EvidenceItem` subtype or retain table with a `kind` field. Add epistemic state, confidence, as-of date, reviewer, scope, and citations. Enforce “supported/contradicted” requires evidence links; one source warns, it does not auto-verify. |
| `ResearchDossier` | Extend | Convert from mutable one-per-topic blob to versioned `ResearchDossierVersion` (same logical concept); capture scope, profile, method, snapshot, created-by, status and review. Existing JSON fields can be backfilled into initial version and then deprecated. |
| `Script` | Retain | Script version identity/status/title/content plus format/profile, parent version, checksum, prompt/provider provenance, dossier version, target runtime and approval linkage. Immutable after review/approval. |
| `Asset` | Retain | Logical media identity with name/type, original source, rights and status. Add library scope and reuse policy. Do not replace current metadata. |
| `Approval` | Retain | Stage decision and reviewer/comments. Add target type/id, target revision/checksum, policy version, actor and audit event details. Make publish approval bind to a particular package and render. |
| `ProductionTask` | Retain | Human workflow task, independent from execution job. Add dependency links, owner actor, blocking reason and artifact references as needed. |
| `MediaJob` | Retain | Worker execution/lease/retry record. Add idempotency key, queue kind, cancellation request, correlation id and structured error class; do not put provider secrets or unredacted sensitive payloads in config. |

### New entities

#### Content and editorial planning

- **ContentProfile**: one channel/category voice and policy configuration. Fields: project, name, subject category taxonomy, audience, language, tone/voice guide, duration bands, claim/evidence rules, sensitive-topic rules, visual style bible, audio rules, default budget mode/caps, version/status. Immutable profile versions are referenced by each editorial plan.
- **EditorialFormat**: reusable, versioned editorial structure, e.g. review, investigation, explainer, documentary, comparison. Fields: name/version, declarative subject tags/eligibility predicates, section grammar, runtime range, evidence requirements, opinion/recommendation policy, required disclosures, scoring weights/rubric configuration, examples and active flag. Profiles reference enabled format ids/versions. Use a generic predicate/rule evaluator over configuration; do not encode subject names such as anime, technology or history as application branches or schema enums. New editorial formats should be addable as data/configuration without a code deployment when they use supported rule operators.
- **EditorialPlan**: topic/profile/format decision record: selected subject framing, viewer promise, central question, angle, target audience/runtime, inclusion/exclusion boundaries, options considered, reason/rule scores, human decision and state. It can create exactly one production episode or be superseded.

#### Research and epistemic content

- **ResearchDossierVersion**: immutable snapshot of research scope, questions, source set, evidence set, contradictions, gaps, narrative opportunities, generated summary, methods and review state.
- **EvidenceItem**: atomic proposition or observation. `kind` = factual claim, estimate, historical report, interpretation, opinion, criticism, recommendation, uncertainty, or question. Fields: text, epistemic status, confidence, temporal/geographic scope, polarity, sensitivity, verification notes and reviewer.
- **EvidenceSourceLink**: many-to-many with source, locator (page/paragraph/timestamp), quote/excerpt hash, relation (supports/contradicts/context), and source independence group. This supports actual corroboration count rather than raw link count.
- **EditorialOpinion** may be a typed evidence item with author/owner and rationale. Opinion must never be represented as “supported fact”; clearly separate evidence underpinning the judgment.

#### Script and visual plan

- **ScriptSection**: ordered version-owned beats/chapters, section type, intended duration, prose/narration, evidence item links, on-screen text, transition and emotional/pacing intent.
- **ScenePlan**: ordered visual unit within a section; stable shot id, duration range, visual intent, shot type, narration/timecode alignment, required facts/labels, asset strategy (archive/licensed/AI image/AI video/original/motion graphic), continuity key, accessibility notes, and status.
- **VisualReference**: reusable image/video/audio/style reference with role (character/object/location/style/voice), source asset/version, clearance policy, attributes/identity constraints and scope. A reference is not automatically licensed for output or model input; policy/terms are checked per use.
- **SceneAssetLink**: chosen asset version per scene/role, selection status, rights check, crop/segment in-out, and alternative candidates. Asset regeneration creates a new result/version and does not destroy the prior selection.

#### Providers and generation

- **AIProvider**: logical adapter identity, modality families, configured/enabled/health state, terms URL/revision, supported regions and secret reference. No credentials in DB. Disable state and last probe timestamp are auditable.
- **ProviderCapability**: model/endpoint capability snapshot: input/output modalities, context/duration/resolution limits, reference support, async behavior, timeout bounds, price dimensions, currency, quote timestamp/expiry, license/retention terms, commercial-use constraints and version. Capabilities are time-sensitive observations, not promises.
- **GenerationRequest**: immutable normalized request and policy snapshot: modality, target scene/asset, provider/model selection or routing policy, prompt/template version, input/reference hashes, output constraints, estimated cost, retry budget, explicit user authorization, idempotency key and state.
- **GenerationResult**: attempt/result row with provider operation id, timestamps, status, sanitized response metadata, actual usage/cost, license/terms snapshot, output asset version(s), and failure classification. Retries are separate attempts and count toward spend limits.

#### Production, editing, QC and publish

- **AssetVersion**: immutable file object (storage URI, checksum, dimensions/codec/duration, derivative relation), acquired/generated method, source/provider/generation link, content hash and rights snapshot. `Asset` remains the logical identity.
- **ProductionBudget**: episode or project budget, currency, zero-cost/hybrid mode, hard cap, per-modality caps, authorized allowance, consumed/reserved amounts, period and actor. Effective limit is the lowest applicable project/profile/episode cap.
- **CostLedgerEntry**: append-only estimate/reservation/capture/release/adjustment/refund event with request/result/job/provider references, input/output usage dimensions, amount, currency, rate-card snapshot and source. Reconcile provider invoices separately; never overwrite actuals with estimates.
- **TimelineComposition**: immutable revision, episode, script version, profile, canvas/fps/color/audio settings, duration, serialization schema version, manifest hash and parent revision.
- **TimelineTrack**: ordered typed lane (`video`, `narration`, `music`, `sfx`, `graphics`, `subtitles`, `adjustment/color`), mute/volume/opacity and blend policy.
- **TimelineClip**: track, asset version, timeline start/duration, media in/out, z-order, transform/crop, gain/pan, transition/effect references, keyframes, scene linkage and provenance. Transitions may be explicit clips or adjacent-clip effects but are schema-versioned.
- **SubtitleTrack/Cue**: language, format, source script/audio alignment, cue start/end, text, speaker/style and review state. Export WebVTT/SRT and optionally burn-in through FFmpeg.
- **QualityEvaluation**: immutable run for a target revision/render, evaluator/rubric version, technical measurements, editorial findings, severity, evidence/timecode, pass/block status and remediation links. Never equate automated pass with human signoff.
- **PublishingPackage**: immutable planned release bundle bound to exact final render and subtitle/thumbnail/metadata versions. Includes title/description/tags/chapters/credits/disclosures/visibility/schedule/rights clearance manifest and upload status. Platform adapter can be added later.

## State and invariants

1. Editorial plan and profile/format snapshots remain inspectable after later template edits.
2. Dossier/script/timeline/package revisions are append-only once approved; corrections create a new revision and invalidate downstream approvals as policy dictates.
3. An evidence item cannot be marked supported/contradicted without citations; “corroborated” requires independent source groups and human-review policy, not merely duplicate URLs.
4. A scene cannot be render-ready if a required asset has unresolved rights, missing file/checksum, or failed technical validation.
5. A paid generation request cannot enter dispatching without a current cost estimate, available budget reservation, enabled provider and explicit authorization whose scope covers modality/provider/model/amount.
6. Actual usage is captured even if the output is rejected. Regeneration consumes another attempt and budget reservation.
7. Render output and publishing approval reference immutable composition revision and checksum. Any composition change requires new QC and approval.
8. Publishing package cannot enter approved/ready state if required QC blocks, rights clearance is incomplete, or final human approval is absent.
9. Storage paths are relative, normalized, checksum-verified and resolved under the configured root using current traversal/symlink protections.

## Safe migration approach

Use additive schema changes. Backfill legacy dossier JSON as an initial dossier version and evidence rows where parsing is reliable; preserve original JSON snapshot for audit. Existing script text becomes a single “legacy full script” section until manually/algorithmically split and reviewed. Keep existing API responses stable via compatibility projections. Do not mass-rewrite records or delete legacy fields in the first releases. Validate row counts, foreign keys, checksum parity and API contract before deprecation.
