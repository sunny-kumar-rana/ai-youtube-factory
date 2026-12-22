# AI YouTube Factory

An AI-assisted documentary production system for a single YouTube channel.

## Initial objectives

- Discover interesting video topics.
- Research and verify information.
- Generate documentary scripts.
- Produce consistent AI narration.
- Prepare and assemble visual assets.
- Render videos using FFmpeg.
- Maintain human approval before publishing.
- Track YouTube performance.

## Production approach

Hybrid: AI-assisted research and production with human creative
decisions and mandatory publishing approval.

## Technology

- Fedora Linux
- Podman
- PostgreSQL
- n8n
- Python
- FFmpeg
- Kdenlive
- ElevenLabs
- YouTube Data API

## Media worker operations

The media worker uses PostgreSQL for job state and `STORAGE_ROOT` for media
files; media bytes are never stored in PostgreSQL. Apply migrations before
starting a worker, then run it from the repository's backend directory:

```bash
cd backend
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.worker
```

The worker validates `ffmpeg`, `ffprobe`, and `STORAGE_ROOT` at startup and
logs the resolved runtime paths. Press `Ctrl-C` to stop after the current loop
iteration. For the containerized worker, build or start only the
`media-worker` service when PostgreSQL is already running:

```bash
podman compose -f infrastructure/podman/compose.yaml build media-worker
podman compose -f infrastructure/podman/compose.yaml up media-worker
```

The service mounts `./storage` at `/app/storage` and connects to PostgreSQL by
the `postgres` service name. Do not start the worker until the storage mount
exists and the database schema is current.
