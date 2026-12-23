# AI YouTube Factory

An AI-assisted long-form production workspace. Existing APIs remain; the additive workflow includes topic intake, editorial plans, research source leads, script review, scenes, timeline renders and approval gates.

## Local application

The backend requires a reachable PostgreSQL database and a database named in `DATABASE_URL`. Keep any existing PostgreSQL/n8n containers and data volumes in place. This checkout could not verify or start the host containers because Podman’s runtime directory is read-only in this environment.

In the backend terminal, configure the URL for your existing database and install the pinned dependencies in an isolated environment:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and set DATABASE_URL to the existing PostgreSQL database.
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```

Run the worker in a second terminal:

```bash
cd backend
.venv/bin/python -m app.worker
```

FFmpeg and FFprobe must be installed for timeline rendering. Run the frontend in a third terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. API base defaults to `http://localhost:8000/api/v1`; override with `VITE_API_URL` if needed. Narration prefers Piper when `PIPER_BINARY` and `PIPER_MODEL` are configured, then falls back to installed eSpeak NG (`ESPEAK_VOICE`, default `en-us`). A finished AI script requires Ollama on loopback and a model already installed. If you choose to install one, a small model such as `qwen2.5:3b` is the intended low-memory path: run `ollama serve`, pull the model yourself, and set `OLLAMA_MODEL=qwen2.5:3b` in `backend/.env`. The app never pulls a model, calls a cloud model, or sends script data to a remote endpoint. Review the selected narration voice and its terms for production use. External providers and paid calls remain disabled.

## First local production

1. In **Topics**, create an active project if there is none, submit a topic, select a content profile and editorial format, and approve the plan.
2. Open **Production**, collect RSS source leads and assess evidence. For a finished script, install/configure a local Ollama model, mark at least one evidence record as a reviewed fact/opinion/claim, then generate and review the new AI draft. The original scaffold draft endpoint remains available.
3. Add the script sections and scene plans. Generate narration after approving the script.
4. Search Wikimedia Commons from the episode workspace. Only public-domain, CC0 and CC BY files are importable; imports remain pending until a human verifies the licence and any other restrictions. You can also upload or register visuals you have rights to use. Assign a ready visual to every scene.
5. Assemble the timeline from scenes, queue the render, and leave the worker running until the job completes.
6. Run technical and editorial QC, review the rendered MP4, and approve the publishing package. This records approval only; it does not upload or publish.

RSS research stores source leads for human assessment. Finished script generation uses only the local Ollama model and reviewed dossier; unavailable local models produce a clear error and no script version is created. Wikimedia Commons search/import is automatic but does not grant automatic licence approval. AI image/video generation and external publishing are unavailable in this local build.

The client provides dashboard, topic intake/discovery, profile/format planning, project creation, script and section editing/review, scene visual plans, asset upload and licence attestation, timeline-manifest authoring, render queue status, technical and editorial QC, human visual review and a publishing approval package. Discovery and research intake parse RSS and Atom; the research UI still treats these as unverified source leads. Visual generation, advanced evidence analysis, per-provider budget configuration, metadata/thumbnail management and publishing upload/analytics integrations are not implemented. Generated script drafts are structured templates and require research and human authoring. Publishing approval records authorization but does not upload or schedule a video.

Provider interfaces expose capability discovery, cost estimates, licensing metadata, generation and regeneration contracts. Provider settings store enablement, HTTPS terms links and environment-variable names; they never store credential values and do not activate an unavailable adapter. Piper and eSpeak NG are local-only narration adapters. Ollama is a loopback-only script provider; it uses no API credits and never downloads a model. Wikimedia Commons is the licensed media search/import adapter. AI image/video generation, external research, music and sound-effect providers remain unavailable; paid provider calls are disabled.

Scheduled discovery can be enabled in n8n by importing `infrastructure/n8n/topic-discovery.json` and activating it after the API is reachable at `host.containers.internal:8000`. The workflow is inactive by default and uses only RSS feeds; reported audience/competition data is not fabricated.

Architecture and API contracts are documented in `docs/architecture/`. Frontend production build and focused timeline tests pass. Backend tests, Ruff, compilation and Alembic checks must be run in a configured Python environment with PostgreSQL available.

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
