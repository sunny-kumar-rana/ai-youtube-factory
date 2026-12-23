# Implementation and validation status

## Implemented in this worktree

- Additive workflow models and migration for topics, configurable categories, profiles, editorial formats/plans, research records, script sections, scenes, timelines, QC, budgets, generation history and publishing packages.
- FastAPI endpoints for manual/RSS/Atom topic intake, per-feed category configuration, research source leads, evidence assessment, editorial plans, script drafts and review, section editing/citation links, scenes, timelines, local narration, render jobs, QC, budgets and publishing approval.
- Local Piper adapter and provider-independent capability, cost, licensing, generation and regeneration contracts. Unconfigured modalities report unavailable. Paid generation and public publishing remain disabled.
- Unique-path media upload with pending status and explicit human licence attestation.
- React/Vite UI for intake, planning, script/section editing, scene plans, asset records, timeline manifests, job status, quality review, budget limits and publishing approval.
- FFmpeg timeline rendering and distinct technical, editorial and human visual review gates.

## Remaining implementation and verification

- Run the additive migration against the supported PostgreSQL version and execute baseline plus workflow backend tests.
- Implement actual configurable research adapters beyond RSS lead collection, claim extraction, contradiction analysis, and evidence-aware script generation. Current generated scripts are structured templates that need human authoring.
- Implement and validate licensed or AI image/video generation adapters. No such provider is configured or simulated as working; no local image/video generation fallback currently exists.
- Expand timeline authoring beyond JSON and scene assembly; implement transitions, text/graphics compositing, audio ducking, colour treatment, subtitle timing and render revisions.
- Add automated loudness/clipping, black/frozen-frame, subtitle-sync and stronger editorial pacing/claim checks.
- Add per-provider budget limits and full provider configuration UX, metadata/thumbnail tooling, and configured upload/scheduling/analytics integrations. Publishing approval currently records authorization only.
- Import and validate the optional n8n RSS discovery flow in an available n8n instance.
- Run an end-to-end local workflow against PostgreSQL with Piper configured and render/review a fixture MP4.

## Validation evidence

Frontend timeline tests (3) and the production Vite build pass. `git diff --check` passes. A synthetic FFmpeg render smoke test passed earlier in this worktree. Python environment setup and Python diagnostics returned `Unsupported dynamic tool namespace: null`; backend tests, Ruff, Python compile checks and database migration application therefore remain unverified. The database container was not accessible to this chat's Podman context.
