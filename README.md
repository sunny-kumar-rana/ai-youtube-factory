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

## Topic discovery and research

The first documentary research module uses configured RSS/Atom feeds. It does
not require API keys and does not scrape arbitrary websites. Configure feeds as
JSON arrays in `backend/.env`:

```dotenv
DISCOVERY_RSS_FEEDS=["https://www.nasa.gov/blogs/feed/","https://www.sciencedaily.com/rss/all.xml","https://spectrum.ieee.org/feeds/feed.rss","https://publicdomainreview.org/feed/"]
RESEARCH_RSS_FEEDS=["https://www.nasa.gov/blogs/feed/","https://www.sciencedaily.com/rss/all.xml","https://spectrum.ieee.org/feeds/feed.rss","https://publicdomainreview.org/feed/"]
```

Apply migrations, then use the API workflow:

```bash
cd backend
.venv/bin/python -m alembic upgrade head

# Discover and persist deduplicated candidates
curl -X POST http://127.0.0.1:8081/api/v1/topics/discover \
  -H 'Content-Type: application/json' \
  -d '{"feeds":["https://example.org/discovery.xml"],"limit":25}'

# Create, score, shortlist, research, and approve only with an explicit
# editorial decision at each status transition.
curl -X POST http://127.0.0.1:8081/api/v1/topics \
  -H 'Content-Type: application/json' \
  -d '{"title":"A hidden infrastructure system","category":"hidden_systems_infrastructure"}'
```

Important endpoints are `GET /api/v1/topics`, `GET /api/v1/topics/{id}`,
`POST /api/v1/topics/{id}/score` or `/rescore`, `/shortlist`, `/research`, `/approve`, and
`/reject`. Research produces source-attributed dossier data. Claims are
created at `/api/v1/topics/{id}/claims` and can only be marked supported or
contradicted when at least one source is linked; a single linked source is
explicitly flagged for independent corroboration. Scores are normalized
editorial heuristics. In particular, competition/saturation is not YouTube
analytics and must not be presented as verified popularity data.
