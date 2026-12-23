# AI YouTube Factory — Architecture Redesign

**Status:** Milestone 1 design baseline
**Repository inspected:** `backend/app`, `backend/migrations`, `storage/`, `infrastructure/podman/`, and `README.md`
**Scope:** Design only. This document does not authorize application changes, migrations, data edits, provider purchases, or API-credit use.

## Executive direction

Evolve the existing FastAPI/PostgreSQL/SQLAlchemy/worker system into a **profile-driven production pipeline** for long-form episodes. Keep the existing topic → research → episode → script → assets → approvals workflow as the compatibility spine. Add explicit editorial profiles and format plans, normalized evidence/script/scene data, provider-neutral generation jobs, cost authorization, timeline composition, reproducible QC, and a publishing package. Keep media bytes in `storage/` (or a future object store) rather than PostgreSQL; keep FFmpeg/FFprobe as the first renderer.

The Silphium package is the reference workflow fixture, but its verified narration is **225.747982 seconds (3:45.75)**, not 8–10 minutes. The script markdown contains an older “8–10 minutes” target; production notes and the scene audio manifest explicitly identify the corrected narration as seven scenes and approximately 225.75 seconds, and say not to pad it. The shot list also records `runtime_seconds: 225.747982`. The existing opening render is only 56.4 seconds of that narration. Treat 3:45.75 as the current source-media duration, not a required target; any future longer cut requires a separately approved script/narration revision.

## Repository audit

### Current implementation

| Area | Observed implementation | Assessment |
|---|---|---|
| API | FastAPI routers in `backend/app/api/routes/`; project, episode, research-source, script, asset, approval, production-task, media-job and topic endpoints | Retain. It is a workable CRUD/API boundary but route functions currently own much workflow orchestration. |
| Persistence | PostgreSQL via SQLAlchemy; Alembic lineage from initial production schema through topic research, license metadata, tasks, media jobs and worker leases | Retain PostgreSQL and Alembic. Additive evolution only; establish migration/rollback and data-backfill discipline. |
| Topic discovery | RSS/Atom reader, title normalization/deduplication, category inference, editorial heuristic score | Retain as a no-paid-service discovery adapter. Extend category/profile routing, multi-source provenance and scheduled orchestration. |
| Research | RSS feed matching; topic-scoped source rows, JSON dossier and claims linked to sources | Retain source/claim concepts. Extend to versioned dossier snapshots, claim-level citations, evidence quality and opinion separation. Research is not yet broad web search or a source-independent provider layer. |
| Scripts | Episode-scoped immutable numbered versions; drafts editable; create-new-version endpoint | Retain version contract. Extend with structured sections, scene links, evidence references, format metadata and generation provenance. |
| Assets | Episode-scoped media records, source URL, license fields/status, checksums and FFprobe metadata | Retain. Extend for reusable library assets, versions/derivatives, subject references, shot usage, provenance chain and rights expiry/territory. |
| Approval | Human decisions for research/script/final video, uniqueness constraints on pending records | Retain as a hard publishing boundary. Extend approvals to immutable artifact/revision hashes and an auditable approval event trail. |
| Work queue | `media_jobs` with lease token, heartbeat, retries, claim/recovery and worker id | Retain queue semantics. Generalize job kinds and idempotency while keeping media jobs compatible. |
| Media processing | Python media processor invokes FFmpeg/FFprobe for metadata, checksum, audio/video processing, thumbnail and `video_render` job type | Retain tools and worker. Replace ad-hoc render config with a validated timeline/render manifest; add QC stages. |
| Storage | `STORAGE_ROOT` with safe relative paths, symlink/traversal rejection and atomic output publication; storage separates scripts, production assets, renders, audio and model files | Retain safety and file-outside-DB pattern. Add managed asset/version directories, manifests and retention rules. |
| Orchestration | n8n is present in Podman compose; app/worker are separately runnable | Retain n8n for schedules/notifications and coarse workflow triggers, not business truth or expensive-operation authorization. |
| UI | No `frontend/` directory or React source was found in the repository tree. | There is no in-repository frontend to preserve or implement against. Define API contracts and acceptance independent of UI; a review interface is a separate project/repository dependency. |
| Dependencies/providers | requirements include API/backend packages; no LLM, image/video generation, cloud storage, or YouTube publishing SDK is installed in the backend requirements. README mentions ElevenLabs and YouTube Data API as technology, not evidence of integrated provider adapters. | Do not assume any provider is implemented, available, or free. Add provider adapters only behind explicit configuration and budget policy. |

### Preserve compatibility

1. Keep current route shapes and field meanings during the first additive releases, especially `/api/v1/topics`, episode scripts, assets, approvals and media jobs.
2. Preserve existing status transitions and the script invariant that edits apply to drafts while later work creates a new version.
3. Keep current RSS and heuristic scoring as named provider/algorithm implementations, rather than replacing them with an opaque LLM score.
4. Preserve existing `assets` metadata and license fields as the initial rights record; never infer permission from a missing license value.
5. Preserve worker lease/recovery behavior and storage path containment guarantees.
6. Keep the publishing approval required. Approval is tied to the exact final render/package revision, not merely an episode status.
7. Do not alter the existing Silphium narration, script, source media, or production assets as part of this design milestone.

## Target architecture

```mermaid
flowchart LR
  UI[Editorial workspace UI] --> API[FastAPI application]
  N8N[n8n schedules / notifications] --> API
  API --> DB[(PostgreSQL: workflow, provenance, costs)]
  API --> ORCH[Application services / workflow coordinator]
  ORCH --> REG[Provider registry + capability catalog]
  REG --> LLM[Language model adapters]
  REG --> R[Research adapters]
  REG --> V[Image / video / audio adapters]
  ORCH --> Q[PostgreSQL-backed job queue]
  Q --> W[Python workers]
  W --> S[(Storage: source, generated, timeline, render)]
  W --> FF[FFmpeg / FFprobe]
  FF --> QC[Technical QC + editorial review bundle]
  QC --> API
  API --> H[Human approval gate]
  H --> P[Publishing package / future platform adapter]
```

**Boundaries:** PostgreSQL records identity, versions, state, rights, provenance and accounting. Storage contains large immutable media artifacts and render outputs. Provider adapters translate capability-neutral requests and report actual usage; application services select policy and own workflow. Workers execute durable jobs, never decide editorial facts or publishing approval. n8n may trigger discovery/reconciliation/notifications, but retries and state transitions remain durable in the application database.

## What changes

### Extend

- `Project` becomes the channel/production container and owns multiple **content profiles** (category scope, audience, voice, safety, evidence and visual policies).
- `Topic` gains intake provenance, normalized subject/category identity, manual/automatic source, and a link to a planned episode/editorial plan. Keep topic scoring separate from facts.
- `ResearchSource`, `ResearchClaim`, and `ResearchDossier` become versioned research records; source links become evidence assertions with claim type and confidence. Opinion/recommendation is represented as editorial reasoning, not a factual claim.
- `Script` remains versioned; a version owns structured sections and scene plans in addition to its rendered full text.
- `Asset` remains the rights-bearing media identity, with immutable file versions/derivatives, provenance, reference roles, and links to scenes/generation requests.
- `Approval` continues to gate transitions while adding subject artifact revision/hash and decision history.
- `MediaJob` remains for backward-compatible media operations and worker leases; new generation and composition requests use typed domain rows plus queue references.

### Add

Content profiles; editorial-format templates; editorial plans; dossier versions; evidence/opinion records; scene plans; visual references; provider registry/capability snapshots; generation requests/results; production budgets/estimates/ledger/authorizations; timeline compositions/tracks/clips; subtitle tracks; quality evaluations; publishing packages and metadata/checklists.

### Replace gradually

- Replace render-job free-form config as the authoritative edit description with versioned, validated timeline composition JSON/schema and stored manifest. Preserve old jobs as legacy render inputs.
- Replace single-row dossier overwrite with immutable dossier revisions and explicit “current approved” selection.
- Move complex route orchestration to application services; do not rewrite all CRUD endpoints at once.
- Replace arbitrary status strings incrementally with documented state machines and database constraints only after compatibility/backfill tests.

### Keep generation distinct from rendering

AI image and video generation are first-class creative production capabilities in the provider registry and generation-request lifecycle. They produce candidate media assets which are rights-reviewed, versioned, selected into scene plans, and only then composed. FFmpeg is the downstream deterministic editing/render backend; its current image/video processing jobs are not the generation abstraction and must not own prompts, provider selection, generation licensing, or regeneration policy.

## Cross-cutting policy

- **No surprise spend:** generation is disabled unless a provider is configured. Estimate first, reserve budget, require explicit permission for every paid operation (or a narrowly scoped, expiring user authorization), then dispatch. If price is unknown or stale, block paid execution.
- **Zero-cost mode:** local/configured zero-charge services or manual asset entry only; “zero-cost” still records compute/storage and must not imply a provider is free.
- **Hybrid mode:** permit selected paid modalities only with per-request approval and hard caps. User-selected budget mode is distinct from provider capability.
- **Provenance:** every research claim and used visual/narration item points to its sources/generation request, provider/model/version, input prompt/reference hash, license assertion and produced asset version.
- **Uncertainty:** “supported”, “contradicted”, “contested”, “inferred”, “opinion”, and “unknown” are distinct. The system must not promote a hypothesis to fact in script generation.
- **Human control:** human approval required at research/editorial plan, script, rights-sensitive visual selection, and final publish package. Automated QC can block for objective failures but cannot approve publication.

## Validation dimensions (separate gates)

- **Documentary workflow validation** checks coherent state and provenance: allowed transitions, required inputs, dossier/script revision links, fact/opinion/uncertainty traceability, rights decisions, budget authorization, retry accounting, stale-approval invalidation and audit history. It is principally state/API/database testing and can pass without claiming an image is aesthetically good.
- **Visual-quality validation** checks actual output and editorial presentation: shot relevance, continuity, composition, framing, readable labels, image defects, motion, transitions, color, pacing, accessibility, reconstruction labeling and human visual approval. It requires rendered samples/full playback and human review; metadata/schema tests cannot substitute.
- **Technical render QC** (duration, stream integrity, codec, black/frozen frames, audio levels, subtitles and decode errors) is an objective third gate. It supports visual/editorial review but replaces neither workflow validation nor visual-quality validation.

## Main architectural weaknesses today

1. One topic dossier row mixes narrative, facts, gaps and bibliography as JSON arrays with no per-item citation or revision identity.
2. Topic category inference is a small title-keyword heuristic; no profile-specific taxonomy, confidence, or human correction feedback exists.
3. Research discovery and dossier collection are feed-specific. Source extraction is limited and does not expose provider-neutral search capability or robust source-quality/corroboration semantics.
4. Topic and episode lifecycles are parallel concepts without an explicit editorial plan bridging approved topic to a production episode.
5. Scripts are text blobs. Existing screenplay timestamps/visual notes are not represented as stable scene/shot entities or aligned narration units.
6. Asset licensing fields are useful but largely unstructured and attached to one episode; they cannot fully represent source variants, AI terms, permitted territory/term, releases, derivatives or chain-of-title.
7. Media job queue is durable but conflates job state and media workflow; provider operations, idempotency keys, usage, cost reservation and cancellation semantics are absent.
8. No first-class timeline, subtitle track, revisioned composition, technical QC evaluation, editorial rubric, or publishing package exists.
9. Project/episode endpoints show no authentication/authorization in the inspected app; a paid-operation permission boundary will require explicit actor identity and audit events before multi-user use.
10. No frontend source exists here; approval, budget and scene-review interactions must be designed as API contracts first and UI implemented in a known workspace.

## Recommended first coding milestone

**Milestone 1: Manual-topic production spine, additive and zero-external-spend by default.** Implement the complete sequence `Manual topic → Content profile → Editorial plan → Research → Script → Structured scenes → Visual plan → Timeline → Render → QC → Human approval`. Use Silphium as the workflow fixture at its actual 3:45.75 narration duration, and treat assets as candidates subject to their current rights states. Separate workflow correctness, technical render QC, and visual-quality review in acceptance. AI image/video generation remains first-class in the target architecture but is excluded from this first implementation slice; the visual plan must represent it as a future-capable acquisition method without conflating it with FFmpeg. Automatic discovery later enters through the same topic/editorial-plan path rather than a parallel workflow. See [FIRST_IMPLEMENTATION_MILESTONE.md](./FIRST_IMPLEMENTATION_MILESTONE.md) for concrete files, contracts and tests.

The detailed entity and interface designs are in [DOMAIN_MODEL.md](./DOMAIN_MODEL.md), [AI_PROVIDER_ARCHITECTURE.md](./AI_PROVIDER_ARCHITECTURE.md), and [VIDEO_PRODUCTION_ARCHITECTURE.md](./VIDEO_PRODUCTION_ARCHITECTURE.md). Sequencing and acceptance criteria are in [IMPLEMENTATION_ROADMAP.md](./IMPLEMENTATION_ROADMAP.md).
