# Implementation Roadmap

## Principles and dependency order

- One complete workflow is the acceptance spine. Silphium's verified narration is 225.747982 seconds (3:45.75); its draft's 8–10 minute target is stale and must not drive runtime assumptions.
- Schema/API changes are additive first. Preserve existing endpoints and create compatibility projections until clients migrate.
- Every milestone has migration/backfill, API, worker, storage, observability, security/rights and test acceptance as applicable.
- Paid operations remain disabled until estimate → explicit authorization → reserve → execute → reconcile is complete and user-visible.
- No migration or data changes are part of this design deliverable.

```mermaid
flowchart TD
  M0[M0: Baseline contracts + fixture] --> M1[M1: Manual-topic production spine]
  M1 --> M2[M2: Automatic discovery into same workflow]
  M1 --> M3[M3: Provider registry + cost/authorization]
  M3 --> M4[M4: AI image/video adapters]
  M1 --> M5[M5: Publishing package / platform adapter]
```

## Milestones

### M0 — Baseline contracts and pilot fixture

**Work:** Document current endpoint/status behavior; establish repository fixture/snapshot for Silphium records and asset manifest; define state vocabulary, identity/actor and revision/hash conventions; inventory storage rights statuses. Make no pilot content edits.

**Dependencies:** None.
**Acceptance:** Contract tests cover existing topic intake/discovery, script versioning, asset metadata, approvals, media job lease/recovery and storage path safety. Fixture references all current pilot materials without mutating them. Identify the absent frontend repository/source explicitly.
**Tests:** Unit tests for state/normalization/hash utilities; API regression tests; migration smoke test on disposable database; storage path tests; baseline test suite in CI.

### M1 — Manual-topic production spine

**Work:** Implement the full sequence: manual topic → content profile → editorial plan → research → script → structured scenes → visual plan → timeline → render → QC → human approval. Keep formats declarative/configurable. Use reviewed existing media and current worker/FFmpeg. Separate documentary workflow validation, technical render QC, and human visual-quality review. Existing Silphium package is a fixture at 225.747982 seconds; its opening render covers only 56.4 seconds.

**Dependencies:** M0 identity/revision conventions.
**Acceptance:** A manually submitted topic completes the spine; timeline renders deterministically; workflow, technical QC and visual review results are separately recorded; final approval references the exact render hash. Existing topic/episode/script/asset/media-job/approval behavior remains compatible. Discovery is not required in this slice but later shares this path.
**Tests:** See [FIRST_IMPLEMENTATION_MILESTONE.md](./FIRST_IMPLEMENTATION_MILESTONE.md).

### M2 — Automatic discovery into the shared workflow

**Work:** Connect existing RSS discovery/scoring and n8n scheduling to the same profile/editorial-plan route used by manual topics. Keep workflow truth in the application database.

**Dependencies:** M1.
**Acceptance:** RSS-discovered topics yield the same topic/profile/editorial-plan entities and transitions as manual intake; no parallel episode path.
**Tests:** discovery dedupe, workflow integration and API compatibility.

### M3 — Versioned dossier and evidence graph

Add dossier revisions and atomic evidence/opinion records; wrap RSS research behind `ResearchProvider`; backfill JSON without rewriting source text. Depends on M1. Test citations, independence, conflict state and legacy response parity.

### M4 — Structured script versions and scene plans

**Work:** Extend script versions with ordered sections, target timing, inline claim links and section-level scene plans; add explicit visual strategy, continuity key and required labels. Keep existing whole-script content as a legacy projection and preserve create-new-version workflow.

**Dependencies:** M3 evidence identifiers.
**Acceptance:** Existing Silphium draft can be represented as a reviewed section/scene plan without changing its original markdown file or narration. Script approval binds to version/hash; changes produce a new version. Runtime estimates and evidence trace are available per section/scene.
**Tests:** immutable versioning, ordering/time validation, fact/opinion traceability, script API compatibility, approval invalidation and serialization round-trip.

### M5 — Rights-aware asset versions, references and timeline rendering

**Work:** Add immutable asset versions/derivatives, visual references, scene-asset links and structured rights review, then a timeline schema/compiler supporting multiple video/audio tracks, overlays, transitions, subtitles and scene timing. Start with reviewed/manual assets and deterministic FFmpeg rendering. Generation remains a separate first-class provider capability; not an FFmpeg operation.

**Dependencies:** M4 scene ids; existing storage safety.
**Acceptance:** Every scene selects a versioned asset or is explicitly unfilled; all pilot manifest entries retain source/acquisition/rights distinctions; unresolved assets block render-ready state; regeneration is modeled as a new version without deleting history. Rights can be checked for intended commercial YouTube use.
**Tests:** rights state matrix, derivative provenance, checksum verification, path containment, metadata extraction and scene readiness tests.

### M6 — Quality evaluation and exact-artifact human approval

**Work:** Add documentary workflow checks, technical QC and visual-quality review as distinct outputs. Bind human approval to render/package hash and maintain decision history. No frontend exists in this repository; UI work is not assumed or included.

**Dependencies:** M2–M5.
**Acceptance:** Technical failures and unresolved rights/evidence blockers prevent ready state; editorial findings point to section/timecode and support human waiver rationale; human approval is mandatory for final package; any relevant edit invalidates prior approval.
**Tests:** synthetic pass/fail media, unsupported claim blocker, waiver audit, hash mismatch, approval idempotency/concurrency, accessibility/caption checks and API authorization tests.

### M7 — Provider registry, estimates, permission and ledger

**Work:** Add capability registry, availability/health snapshots, normalized interfaces, rate-card/estimate records, scoped explicit authorization, reservations, append-only actual usage ledger and unresolved-operation reconciliation. Add deterministic fake adapters only.

**Dependencies:** M0 actor/audit, M4 asset provenance, M6 reviewer/budget UX contract.
**Acceptance:** no provider call can execute without enabled capability and required permission; unknown/stale cost blocks paid work; zero-cost mode rejects paid capabilities; hybrid request reserves against hard cap; timeout does not trigger a potentially double-billed blind retry; all attempts and actuals remain accounted.
**Tests:** decision matrix across modes, over-budget/concurrency races, cost variance, retry ceilings, auth scope expiry, unavailable provider, unknown outcome reconciliation and secret/log redaction.

### M8 — AI image/video and other first modality adapters

**Work:** Add adapters for AI image/video as first-class creative asset producers (and other modalities as prioritized) only after provider, terms, privacy, licensing, price and operational behavior are explicitly selected. Add configuration and off switches; no paid call in CI.

**Dependencies:** M7 and explicit product/provider selection.
**Acceptance:** capability detection/quote freshness, cost ceiling, timeout, retry, cancellation, terms snapshot and asset/result normalization meet contract; manual fallback works; paid integration tests use mocks or recorded fixtures; live test requires separately authorized user action.
**Tests:** adapter contract suite, sanitized payload/rights fixtures, simulated provider errors, no-credit CI, capped live smoke only when explicitly approved.

### M9 — Publishing package and platform adapter

**Work:** Export a local package with render, captions, thumbnail, metadata, credits, disclosures and rights manifest. Add YouTube API adapter only after credentials, policy, review and human-approval constraints are designed.

**Dependencies:** M6; M7 for any paid services.
**Acceptance:** package is reproducible and tied to exact QC-passed render; approval is required before upload; upload is resumable/idempotent, visibility defaults safely, and publish result is auditable.
**Tests:** package validation, missing-credit/right blocks, approval/hash check, mock upload retries and no-publication integration tests.

## Pilot definition of done

- The Silphium source package is represented at 225.747982 seconds (3:45.75), with no 8–10 minute assumption from stale draft metadata.
- Research dossier is versioned; material historical/scientific assertions are traceable to sources, and contested identities/causes remain explicitly uncertain.
- Script version is divided into timed sections/scenes and approved without modifying the existing narration file.
- Every used visual has source/rights status and attribution/label; no pending item enters the final render without an explicit reviewed disposition.
- Timeline is reproducible, has narration plus selected visual/music/SFX/subtitle tracks as applicable, and is rendered through FFmpeg/FFprobe.
- Documentary workflow validation, technical render QC and visual-quality review are separately recorded; a human approves the exact final render/package hash before any publish action.
- Actual external spend is zero unless a separate, scoped paid-operation permission was explicitly given; the first coding milestone should target zero-cost/manual mode.

## Delivery governance and rollback

Use one additive Alembic revision per milestone slice where practical, with reversible schema changes and explicit backfill scripts. Avoid destructive downgrade of data-bearing tables; document forward repair. Roll out read paths before write paths, dual-write only with parity assertions, and retire legacy projections only after callers are migrated. Store migration checksums and pre/post counts; run against a disposable copy before production. Keep all media side effects outside transaction retries and use idempotency/outbox patterns.

Acceptance requires API contract tests, SQL/migration tests, provider fakes, worker integration, storage safety and focused media-render fixtures. A full long-form render can be a milestone gate, but routine CI should use a short representative fixture and never call paid services.
