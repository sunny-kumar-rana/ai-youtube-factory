# First Implementation Milestone — Minimal Production Spine

**Purpose:** Deliver one complete manual-topic-to-human-approval path without introducing paid generation or changing existing production/media records. This is an implementation specification only; no code or migration is created by this document.

## Scope and pilot facts

```text
Manual topic → Content profile → Editorial plan → Research → Script
→ Structured scenes → Visual plan → Timeline → Render → QC → Human approval
```

Automatic RSS discovery is intentionally after this slice; it must create/attach the same `Topic` and enter the same profile/editorial-plan workflow. The Silphium material is a fixture, not a required runtime target: its scene audio manifest totals **225.747982 seconds (3:45.75)** across seven scenes, while its script markdown's 8–10 minute target is stale. The opening MP4 is 56.4 seconds. Keep existing narration and media files unchanged. Use existing assets only when their current rights status has an explicit human disposition.

The milestone validates three different things:

1. **Documentary workflow correctness:** state transitions, revision/provenance links, evidence trace, rights gate, render association and approval invalidation.
2. **Technical render QC:** decodability, expected duration/streams, file integrity, frame/audio constraints, subtitle validity and measurable errors.
3. **Visual quality:** scene relevance, visual continuity, legible labels, crop/composition/motion, reconstructions/uncertainty presentation, pacing and accessibility, reviewed by a human. A technical pass is not a visual-quality pass.

## Exact file plan

### Add

| File | Responsibility |
|---|---|
| `backend/app/models/content_profile.py` | Profile and immutable profile revision/config snapshot for audience, channel voice, subject tags, evidence/visual policies and duration bounds. |
| `backend/app/models/editorial_plan.py` | Versioned format definition plus topic/profile/format decision and plan-to-episode bridge. Format definitions are generic data/configuration, not subject-specific Python branches. |
| `backend/app/models/script_section.py` | Ordered sections/beats under a script version, intended duration and evidence links. |
| `backend/app/models/scene_plan.py` | Structured scene/shot timing, visual intent, acquisition method, required text/labels, continuity key, and asset candidates/selection status. Acquisition enum includes `ai_image` and `ai_video` as planned methods even though adapters are out of scope. |
| `backend/app/models/timeline.py` | Immutable composition revisions, multi-lane tracks/clips, transitions/overlays and subtitle cues. |
| `backend/app/models/quality_evaluation.py` | Separate workflow, technical-render and visual-review evaluation types tied to exact revisions/artifacts. |
| `backend/app/schemas/content_profile.py` | Profile create/read/update contract with revision semantics. |
| `backend/app/schemas/editorial_plan.py` | Format/plan request and response contracts. |
| `backend/app/schemas/scene_plan.py` | Section/scene/visual-plan contracts and timing validation. |
| `backend/app/schemas/timeline.py` | Versioned composition/track/clip manifest contract. |
| `backend/app/schemas/quality_evaluation.py` | Finding severity, gate status, timecode/scene reference and reviewer disposition. |
| `backend/app/services/editorial_planning.py` | Generic format eligibility and rationale from configured format definitions; no category-specific hardcoded workflow. |
| `backend/app/services/production_workflow.py` | Application-level state transitions and readiness predicates for the production spine. |
| `backend/app/services/timeline_compiler.py` | Validate timeline and compile deterministic, shell-free FFmpeg argument/filter graph and render manifest. |
| `backend/app/services/quality_checks.py` | Technical checks and workflow invariants. Visual quality remains human-reviewed, supported by a review bundle rather than a machine score. |
| `backend/app/api/routes/content_profiles.py` | Profile endpoints. |
| `backend/app/api/routes/editorial_plans.py` | Format catalog and topic planning endpoints. |
| `backend/app/api/routes/scenes.py` | Structured section/scene and visual-plan endpoints. |
| `backend/app/api/routes/timelines.py` | Timeline revisions, validation and render request endpoints. |
| `backend/app/api/routes/quality.py` | Workflow/technical evaluation and human visual-review submission endpoints. |
| `backend/tests/test_content_profiles.py` | Profile/version rules and API behavior. |
| `backend/tests/test_editorial_planning.py` | Generic format matching, rationale and human override. |
| `backend/tests/test_production_workflow.py` | End-to-end state and gate invariants. |
| `backend/tests/test_scene_plan.py` | Scene order/timing/evidence/acquisition validation. |
| `backend/tests/test_timeline_compiler.py` | Multi-track schema/compiler unit fixtures. |
| `backend/tests/test_quality_checks.py` | Workflow and technical QC separation/failure cases. |
| `backend/tests/test_production_spine_integration.py` | Manual topic → approved artifact flow on disposable test DB and short media fixture. |
| `backend/migrations/versions/<new_revision>_add_production_spine.py` | One additive revision (or dependency-ordered additive revisions if review requires separation) for new rows/relations/indexes only. This is a future implementation file, not created now. |

### Change

| File | Minimal change |
|---|---|
| `backend/app/models/__init__.py` | Register new SQLAlchemy models in metadata. |
| `backend/app/schemas/__init__.py` | Export new schemas where project conventions require it. |
| `backend/app/main.py` | Include new API routers under existing `/api/v1`; preserve all current routers and health route. |
| `backend/app/models/project.py` | Add optional profile relationship only; preserve existing project columns/API shape. |
| `backend/app/models/episode.py` | Add nullable editorial-plan/current-revision links; preserve existing episode fields and creation path. |
| `backend/app/models/script.py` | Add optional structured-section relation, snapshot/revision checksum and plan/dossier provenance; retain current `content`, version uniqueness and draft-edit/new-version semantics. |
| `backend/app/models/approval.py` | Add optional target revision/hash fields or a compatible target reference; retain current episode/script/asset approvals and partial uniqueness behavior. Final approval must bind to a render/package hash. |
| `backend/app/models/media_job.py` | Add optional composition revision/correlation/idempotency references if needed; do not break existing job types/config or lease fields. |
| `backend/app/api/routes/topics.py` | Keep `POST /topics` unchanged; add optional new workflow links only through separate endpoints, not required fields on old clients. |
| `backend/app/api/routes/scripts.py` | Keep all existing script paths/responses valid; provide structured sections through new endpoints or additive optional response fields. |
| `backend/app/api/routes/approvals.py` | Preserve existing decisions; enforce exact render hash only for the new final-render approval path. |
| `backend/app/api/routes/media_jobs.py` | Preserve current media job API; enqueue a validated timeline render using the existing worker/job mechanism. |
| `backend/app/services/media_processor.py` | Add a render operation consuming compiler-produced manifest/arguments. Do not treat this as image/video generation. Keep current operations unchanged. |
| `backend/app/services/storage_paths.py` | Reuse existing path safety and output publication; change only if composition manifests need a safe managed subpath. |
| `backend/tests/conftest.py` | Add model/router fixtures and migration-backed disposable DB setup without changing production records. |
| `backend/tests/test_topics.py`, `test_scripts.py`, `test_approvals.py`, `test_media_jobs.py`, `test_media_worker_integration.py` | Add compatibility assertions for current endpoints, versions, decisions, leases and jobs. Existing tests remain. |

No frontend file is added or changed: there is no React tree in the repository. Endpoint usability is validated via OpenAPI/API contract tests and command-line/test clients. A frontend implementation/repository and UX for human visual review are unresolved dependencies; this milestone's review submission API can record reviewer identity/disposition and a render/review artifact reference, but cannot itself deliver an in-browser review experience.

## Existing APIs and models to reuse

| Spine step | Reuse |
|---|---|
| Manual topic | `POST /api/v1/topics`, `Topic`; preserve category/title/summary and dedupe behavior. |
| Content profile / editorial plan | New entities above; associate plan to existing `Topic`, `Project` and eventually `Episode`. |
| Research | Existing `POST /api/v1/topics/{topic_id}/research`, topic sources, `ResearchSource`, `ResearchDossier`, `ResearchClaim`; new plan-scoped snapshot/linking is additive. RSS research remains current provider. |
| Script | `Episode`, `Script`, existing `/episodes/{episode_id}/scripts`, new-version route and approval; add structured sections instead of replacing `content`. |
| Scenes / visual plan | New `ScriptSection` and `ScenePlan`; reuse `Asset` including existing source/license/status/checksum/media metadata. No auto-clearance. |
| Timeline / render | New `TimelineComposition` rows/compiler; existing `MediaJob`, `media_jobs` routes, queue leases, `media_processor`, worker, `storage_paths`, FFmpeg/FFprobe. |
| QC / approval | New `QualityEvaluation`; reuse `Approval` and extend only the final-render target binding. Human decision remains mandatory. |

## API contracts (proposed)

All new endpoints live below `/api/v1`; UUIDs, UTC timestamps and explicit state values follow existing API conventions. These contracts are additive; exact casing/schema can follow current Pydantic conventions at implementation.

1. `POST /topics` — existing request/response remains valid; manual topic is created in existing discovered state.
2. `POST /projects/{project_id}/content-profiles` — create a profile revision; `GET /projects/{project_id}/content-profiles` — list active/history; `GET /content-profiles/{profile_id}` — read. Update creates a new revision rather than mutating a revision referenced by a plan.
3. `GET /editorial-formats?profile_id=...&subject_tags=...` — list declarative definitions with eligibility/rationale; `POST /topics/{topic_id}/editorial-plans` body includes `profile_id`, `format_id`/version, framing, promise, duration target and optional human override rationale; response includes immutable profile/format snapshots and status. `GET /editorial-plans/{plan_id}` and `POST /editorial-plans/{plan_id}/approve` record editorial decision.
4. Research uses existing `POST /topics/{topic_id}/research`; `POST /editorial-plans/{plan_id}/research-snapshot` associates the current source/dossier revision and produces a reviewable plan-scoped snapshot. Existing topic research responses remain valid.
5. Existing `POST /episodes/{episode_id}/scripts` remains valid. New `POST /episodes/{episode_id}/scripts/{script_id}/sections` creates ordered structured sections or `PUT .../sections` replaces the draft's section set with optimistic revision check. `GET .../sections` returns timing/evidence mappings. Approved scripts are immutable; create a new script version for edits.
6. `POST /scripts/{script_id}/scenes` creates scene/shot plans; `GET /scripts/{script_id}/scenes` lists ordered plans; `PATCH /scenes/{scene_id}` updates draft-only details with revision check. Scene fields include script section, stable shot key, order, start/end or duration, narration span, visual intent, acquisition strategy, required on-screen text/accuracy label, continuity key and selected/candidate existing asset ids.
7. `POST /episodes/{episode_id}/timelines` creates a composition revision from manifest; `GET /timelines/{timeline_id}` reads it; `POST /timelines/{timeline_id}/validate` returns errors/warnings and blockers; `POST /timelines/{timeline_id}/render-jobs` requires workflow and rights readiness, then creates the existing media job type. Multi-track manifest supports parallel tracks and clip start/end, media in/out, z-order, overlay, transition, gain/opacity, subtitle cue and scene linkage.
8. `POST /timelines/{timeline_id}/quality-evaluations` creates a technical/workflow evaluation; `GET /renders/{render_id}/review-bundle` returns render metadata, contact sheet/frame/timecode references, scene/rights/evidence context and check results; `POST /renders/{render_id}/visual-review` records human reviewer, rubric version, findings/timecodes, decision and render checksum.
9. Existing `POST /approvals` or current approval decision endpoints remain compatible. New final-render approval must include/resolve `render_id`, `timeline_revision` and checksum; reject stale or changed artifacts. `GET /episodes/{episode_id}/production-readiness` reports each independent gate and unresolved blocker.

Mutation endpoints use optimistic revision/checksum checks and are idempotent where they create jobs. New endpoints return structured 4xx conflicts for stale revisions, unresolved rights, missing evidence or blocked readiness. Authentication/actor identity is a prerequisite for meaningful human approval; if current deployment remains single-user, the implementation still records the configured reviewer identity and must not infer approval from job completion.

## Database migration dependencies

Current migration files form the inspected chain whose latest revision is `5c0f8d2c1a7e` (`add_topic_discovery_research`), following the worker lease and production schema revisions. The first new migration must therefore declare `down_revision = "5c0f8d2c1a7e"` **only after confirming the deployed database is actually at that revision**. Do not edit any historical revision.

Proposed additive order (can be one reviewed transaction/revision if FK cycles are avoided):

1. Create profile and generic editorial-format/version tables.
2. Create editorial-plan table with FK to topic/profile/format; add nullable FK from episode to plan after tables exist.
3. Create script-section and scene-plan tables tied to existing script ids; add evidence-link FK only when the chosen research evidence design exists (otherwise preserve the existing claim/source link first).
4. Create timeline composition/track/clip/subtitle tables tied to episode, script and existing assets; do not constrain legacy jobs.
5. Create quality-evaluation table and additive approval target fields/indexes.
6. Add indexes/checks for unique revision numbers, scene/track order, nonnegative durations, bounded gains/opacities and valid states. Use constraints compatible with existing PostgreSQL version.

Backfill is intentionally conservative: no application data is rewritten in the first deploy. New nullable relations permit legacy rows to remain unchanged. If pilot content ingestion is implemented, it should be an explicit idempotent import command/service with dry-run, report and parity checks—not an Alembic side effect. Never update/delete existing media or narration records. Migration acceptance includes upgrade and supported downgrade behavior on a disposable database, row-count/parity checks and running the old API/test suite against the migrated schema.

## Testing strategy

### Documentary workflow correctness

- API contract tests for manual topic, profile, plan, research snapshot, script version, section/scene, visual plan, timeline, render job, readiness and approval.
- State-machine and concurrency tests: invalid transitions, duplicate plan/section order, stale revisions, approval binding, downstream invalidation and idempotent render-job creation.
- Provenance/evidence tests: plan snapshots profile/format revision; script fact links point to existing claim/source evidence; uncertainty/opinion remains typed; scene links to correct script span; selected assets retain rights state.
- Backward-compatibility tests for all current requests/responses and status behavior, including topic dedupe, research sources, draft edit/new-version, asset fields, approval constraints and media job leases.
- Migration tests from pre-milestone schema with existing records and no record mutation; compare IDs, important fields, checksums and media paths before/after.

### Timeline/render technical QC

- Unit-test manifest schema/compiler using at least two overlapping video tracks and three audio tracks, transition, overlay, captions, gap/hold and rational frame timing.
- Test command construction without shell interpolation, path containment, missing/rights-blocked assets, clip bounds, unsupported schema version, audio/video alignment and deterministic manifest hash.
- Worker integration uses a short synthetic fixture only; verify lease recovery, duplicate delivery, staging/atomic output, FFprobe stream/duration and checksum. Do not modify or regenerate Silphium audio/video.
- Fault fixtures include malformed media, short audio, missing stream, black/freeze threshold, invalid subtitle times and render failure.

### Visual-quality validation

- Provide a review bundle with contact sheet/frames and scene/shot timing; record a human pass/changes-requested decision and findings by scene/timecode.
- Human rubric covers relevance, continuity, composition/crop, label readability, epistemic/reconstruction labels, transitions, pacing and accessibility.
- A workflow unit test must not claim visual acceptance. A render-QC pass does not satisfy the human visual-review gate.

No test calls an external AI provider or consumes credits. No dependency install is required for the design milestone; implementation can use existing tools and dependencies first.

## Acceptance criteria

1. A manual topic can advance through profile selection and a declarative editorial plan, then research and script creation without bypassing required editorial decisions.
2. Script is versioned and divided into ordered, timed sections; structured scenes reference sections and contain usable visual plans with no mandatory vendor-specific fields.
3. The timeline supports concurrent video and audio tracks, transitions, overlays, subtitles and scene timing, validates completely, and renders with the existing FFmpeg worker using existing/reviewed media.
4. Workflow validation, technical QC and human visual review are three separately persisted outcomes. A pass in one cannot auto-pass another.
5. Rights/readiness blockers are visible and block final approval; existing Silphium pending/unknown rights are not silently interpreted as cleared.
6. Human approval references the exact render and timeline checksum; any content change invalidates the affected downstream approvals.
7. Existing endpoints remain usable and existing topic/script/asset/approval/media-job records remain unchanged by migration.
8. No paid services/providers are called, no credits consumed and no publishing action occurs.
9. Automatic RSS discovery can be connected later through existing topic intake to the same plan path without duplicate workflow models.

## Backward compatibility requirements

- Keep current `/api/v1` routes, field names, status meanings and response requirements for old callers. New fields are optional in old response schemas or exposed through new endpoints.
- Do not repurpose `Topic.category`, `Episode.status`, `Script.content`, `Asset.status`, `Approval.stage/decision`, or existing `MediaJob.job_type/config` meanings.
- Preserve script `episode_id + version` uniqueness and the existing draft-only edit/new-version behavior.
- Preserve partial unique approval indexes and existing worker lease-token/heartbeat/recovery guarantees.
- Use nullable FKs and compatibility projections; never force all old episodes/topics to have profiles, plans, sections or timelines during migration.
- Keep existing asset storage paths/checksums/license fields as historical truth; rights migration must not upgrade `unverified` to `cleared`.
- Keep existing render files byte-for-byte; new render output gets a new destination/version.
- Do not assume or create a React frontend in this repository.

## Explicit exclusions

- Automatic discovery scheduling and source-provider expansion (future M2; manual submission is the first intake).
- AI provider registry runtime, model integrations, image generation, video generation, TTS, music or SFX generation, paid and free external APIs, and provider credentials. The domain/timeline must accommodate these later; no FFmpeg filter is mislabelled as AI generation.
- Budget ledger/reservation/permission implementation (required before any paid provider call).
- YouTube upload/publishing API, scheduled posting, analytics and channel automation.
- New React app or in-browser editor/review UI; no frontend is present in this repository.
- Changes to Silphium script, narration/audio, images, source files, asset manifest or existing renders.
- Broad multi-channel tenancy/auth redesign, a complete asset marketplace/catalog, automated legal clearance, and full video-generation consistency scoring.
- Destructive data migration, historical revision editing, production database changes, dependency installation, commit or push.

## Unresolved architectural decisions

1. **Actor/authentication:** current inspected API exposes no auth layer. Decide the identity/authorization implementation before multi-user reviews or paid approvals; a reviewer string is not sufficient security.
2. **Evidence normalization boundary:** decide whether `ResearchClaim` evolves into generic `EvidenceItem` or remains factual claim with linked opinion/evidence tables; choose before M3 migration design.
3. **Profile versus format ownership:** decide whether formats are project-global, profile-owned, or globally versioned and profile-enabled. The API contract assumes globally reusable definitions filtered by profile.
4. **Asset reuse and rights scope:** decide whether assets are global library records with episode-use rows or remain episode-owned with explicit reuse links. First milestone can reuse existing episode assets without solving full catalog governance.
5. **Timeline serialization and renderer scope:** choose canonical JSON schema/version and whether transitions/effects are normalized tables, manifest-only JSON, or hybrid. Proposed hybrid requires compatibility fixtures before freezing v1.
6. **Visual review surface:** identify the intended frontend repository and whether it can access local render/contact-sheet files; the current repository cannot supply that UI.
7. **Pilot editorial target:** confirm whether the goal is a 3:45.75 complete cut, or a future longer revision. Existing production notes favor actual narration and forbid padding; the architecture assumes current source duration until a new approved script/audio exists.

## Implementation sequence

1. Confirm deployed Alembic revision, auth/actor plan, and profile/format ownership; capture current API and record/checksum baseline.
2. Add profile and declarative format/plan schema + migration; keep manual topic API unchanged and test old clients.
3. Add research snapshot/evidence linkage with compatibility projection, then script sections and structured scene plans.
4. Add visual plan/rights readiness, timeline schema/compiler and multi-track validation.
5. Integrate render composition through current media job/worker/storage safety; use a short synthetic render test and the existing Silphium references read-only.
6. Add independent workflow and technical QC persistence; provide review bundle and human visual-review/approval contract tied to hashes.
7. Run migration/API/worker tests, document rollout/backfill results, and stop before provider/publishing work.

Only after this spine is accepted should RSS discovery be wired into the same workflow, followed by provider registry/cost permissions, AI image/video adapters, and publishing packages/platform integration.
