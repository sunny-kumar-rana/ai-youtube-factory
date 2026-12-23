# First implementation milestone: local production spine

Implemented API sequence: manual topic or RSS discovery → content profile and format → editorial plan/approval → RSS source-lead dossier → episode → versioned labeled script draft and human review → structured sections/scenes → multitrack timeline → worker render → technical QC → separate human visual review → publishing package approval.

## Files

- Added `backend/app/models/workflow.py`; registered in `backend/app/models/__init__.py`.
- Added `backend/app/api/routes/workflow.py`; mounted by `backend/app/main.py`.
- Added `backend/app/services/local_narration.py` and `timeline_renderer.py`.
- Updated `backend/app/models/episode.py`, `media_job.py`, media-job schemas, worker, queue, processor, storage paths and settings.
- Added Alembic revision `backend/migrations/versions/9d2a7c4e1f60_add_production_workflow.py`.
- Added Vite/React client in `frontend/`.

## API contracts

- `POST /api/v1/topics` `{title, category, summary?, source_url?}`; normalized duplicate returns 409.
- `POST /api/v1/topics/discover` `{feeds, limit}`; RSS failures and metric caveat returned.
- `POST /api/v1/topics/{id}/editorial-plans` `{profile_id, format_id, framing, promise, target_duration_seconds, tone, spoiler_policy?}`; plan starts draft.
- `POST /api/v1/editorial-plans/{id}/approve`; then `POST /api/v1/topics/{id}/episodes` requires an active project.
- `POST /api/v1/topics/{id}/research` `{feeds, limit}`; creates versioned source leads marked unassessed.
- `POST /api/v1/episodes/{id}/generate-script` creates a labeled template draft; `POST /api/v1/scripts/{id}/human-review` `{reviewer, approved, comments?}` records human decision.
- `POST /api/v1/scripts/{id}/sections`, `/scenes`; `POST /api/v1/episodes/{id}/timelines` `{manifest}` (1920×1080/30 FPS tracks).
- `POST /api/v1/timelines/{id}/render-jobs`; existing worker executes `timeline_render`.
- `POST /api/v1/timelines/{id}/technical-qc`; `POST /api/v1/timelines/{id}/visual-review` `{reviewer, passed, findings}`.
- `POST /api/v1/episodes/{id}/publishing-packages`; `/api/v1/publishing-packages/{id}/approve` requires a visually reviewed timeline.
- `GET /api/v1/script-generation/provider` reports whether an already-installed loopback Ollama model is available. `POST /api/v1/episodes/{id}/generate-ai-script` creates a full draft only from an approved plan and assessed evidence; it never downloads a model or calls a cloud endpoint.
- `GET /api/v1/episodes/{id}/visual-search?query=...` searches Commons. `POST /api/v1/episodes/{id}/visual-import` downloads only recognized public-domain, CC0 or CC BY media and stores it pending human licence review.

Migration is additive (new tables, nullable episode-plan link, new job type). Existing routes and records remain. PostgreSQL migration/regression tests and a local render test are required. Existing active project and local storage are prerequisites. FFmpeg/FFprobe are required for rendering; Piper model is optional and user-supplied.

Explicit exclusions: paid calls, unlicensed footage, public upload, downloaded voice models, automatic fact verification, n8n-dependent execution, fully featured editor UI, provider activation, analytics, scheduled discovery, and exhaustive technical/editorial QC.
