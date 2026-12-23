# Implemented architecture

This worktree extends the existing FastAPI/PostgreSQL/SQLAlchemy/Alembic application, durable media worker, local storage and FFmpeg/FFprobe. Existing project, episode, script, asset, approval and media-job routes remain. The repository had no React frontend; a Vite/React client now lives under `frontend/`.

```mermaid
flowchart LR
  T[Manual topic / RSS / Atom] --> P[Profile + metadata-ranked format + editorial plan] --> R[Research dossier]
  R --> S[Script + human review] --> V[Scenes + visual assets]
  V --> TL[Timeline] --> W[Leased media worker + FFmpeg]
  W --> Q[Technical QC] --> H[Human visual review] --> U[Publishing package approval]
```

New workflow entities are additive. `episodes.editorial_plan_id` is nullable; the existing job constraint is extended for `timeline_render`, and a follow-up nullable claim link supports explicit source conflict review. RSS/Atom results are unverified source leads. Format recommendations use format-configured tags and are labeled as metadata heuristics. Template script generation is labeled as such. Piper is available only when a local executable/model is configured. External AI providers are disabled; no paid API call is made. Timeline rendering is a durable job and uses safe storage-path resolution and `shell=False` FFmpeg invocation.

Timeline validation, technical QC and human visual review are separate persisted evaluations. Technical QC checks render integrity, streams, resolution, frame rate and codecs; it does not establish editorial quality. Publishing package approval requires a human-passed visual review. No upload endpoint is implemented.

Known gaps: scheduled discovery is not deployed; external LLM/image/video/music adapters are not activated; the frontend provides RSS source-lead inspection, scene planning, asset upload and licence attestation, timeline JSON authoring, technical/editorial QC actions and publishing approval, but not advanced evidence review, visual generation, rich timeline editing controls, metadata/thumbnail tools or publishing integrations. Technical black/frozen frame, loudness and subtitle-sync analysis remain incomplete. Provider-neutral capability, cost, licensing, generation and regeneration contracts exist; only Piper is executable and paid providers remain disabled.
