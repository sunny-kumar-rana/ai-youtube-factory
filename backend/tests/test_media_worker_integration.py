import hashlib
import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from conftest import test_engine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from test_media_jobs import create_test_asset, create_test_episode, create_test_job

from app import worker
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.models.asset import Asset
from app.models.media_job import MediaJob
from app.services.media_queue import (
    claim_next_job,
    complete_job_with_output,
    recover_expired_jobs,
)
from app.services.storage_paths import resolve_input_path


@pytest.fixture
def worker_integration(tmp_path, monkeypatch):
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg and ffprobe are required for media integration tests")

    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", storage_root)

    session_factory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    db = session_factory()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    try:
        with TestClient(app) as client:
            yield client, db, storage_root
    finally:
        app.dependency_overrides.clear()
        db.close()


def _create_synthetic_video(storage_root: Path) -> tuple[str, Path]:
    relative_path = "fixtures/integration-source.mp4"
    source = storage_root / relative_path
    source.parent.mkdir(parents=True)

    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x240:r=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
    )
    return relative_path, source


def _claim_and_process(db: Session, job_id: UUID, worker_id: str) -> MediaJob:
    claimed = claim_next_job(db, worker_id)
    assert claimed is not None
    assert claimed.id == job_id

    worker.process_claimed_job(
        job_id=claimed.id,
        worker_id=worker_id,
        lease_token=claimed.lease_token,
        job_type=claimed.job_type,
        input_path=claimed.input_path,
        output_path=claimed.output_path,
        config=claimed.config or {},
    )

    db.expire_all()
    completed = db.get(MediaJob, job_id)
    assert completed is not None
    return completed


def test_real_media_pipeline_metadata_checksum_and_video_output(worker_integration):
    client, db, storage_root = worker_integration
    relative_source, source = _create_synthetic_video(storage_root)
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id, relative_source)

    metadata_response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="metadata_extraction",
    )
    assert metadata_response.status_code == 201
    metadata_job = _claim_and_process(
        db,
        UUID(metadata_response.json()["id"]),
        "integration-metadata-worker",
    )
    assert metadata_job.status == "completed"

    checksum_response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="checksum",
    )
    assert checksum_response.status_code == 201
    checksum_job = _claim_and_process(
        db,
        UUID(checksum_response.json()["id"]),
        "integration-checksum-worker",
    )
    assert checksum_job.status == "completed"

    video_response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_processing",
        config={
            "operation": "resize",
            "output_format": "mp4",
            "resolution": "720p",
        },
    )
    assert video_response.status_code == 201
    video_job_id = UUID(video_response.json()["id"])
    video_job = _claim_and_process(
        db,
        video_job_id,
        "integration-video-worker",
    )

    assert video_job.status == "completed"
    assert video_job.output_path is not None
    output = resolve_input_path(video_job.output_path)
    assert output.stat().st_size > 0
    assert b"ftyp" in output.read_bytes()[:32]

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert float(json.loads(probe.stdout)["format"]["duration"]) > 0

    db.expire_all()
    saved_asset = db.get(Asset, UUID(asset["id"]))
    assert saved_asset is not None
    assert saved_asset.mime_type == "video/mp4"
    assert saved_asset.width == 320
    assert saved_asset.height == 240
    assert saved_asset.video_codec == "h264"
    assert saved_asset.audio_codec == "aac"
    assert saved_asset.checksum_sha256 == hashlib.sha256(
        source.read_bytes()
    ).hexdigest()

    temporary_outputs = [
        path
        for path in storage_root.rglob("*")
        if path.is_file() and path != source and path != output
    ]
    assert temporary_outputs == []


def test_worker_failure_retry_and_lease_fencing(worker_integration, monkeypatch):
    client, db, storage_root = worker_integration
    relative_source, _source = _create_synthetic_video(storage_root)
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id, relative_source)

    failed_response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="checksum",
    )
    failed_job_id = UUID(failed_response.json()["id"])
    failed_claim = claim_next_job(db, "integration-failing-worker")
    assert failed_claim is not None
    real_processor = worker.process_media_job

    def fail_processing(*args, **kwargs):
        raise RuntimeError("synthetic worker failure")

    monkeypatch.setattr(worker, "process_media_job", fail_processing)
    worker.process_claimed_job(
        failed_claim.id,
        "integration-failing-worker",
        failed_claim.lease_token,
        failed_claim.job_type,
        failed_claim.input_path,
        failed_claim.output_path,
        failed_claim.config or {},
    )

    db.expire_all()
    failed_job = db.get(MediaJob, failed_job_id)
    assert failed_job is not None
    assert failed_job.status == "failed"
    assert "synthetic worker failure" in failed_job.error_message

    retry_response = client.post(f"/api/v1/media-jobs/{failed_job_id}/retry")
    assert retry_response.status_code == 200
    retried_claim = claim_next_job(db, "integration-retry-worker")
    assert retried_claim is not None

    monkeypatch.setattr(worker, "process_media_job", real_processor)
    worker.process_claimed_job(
        retried_claim.id,
        "integration-retry-worker",
        retried_claim.lease_token,
        retried_claim.job_type,
        retried_claim.input_path,
        retried_claim.output_path,
        retried_claim.config or {},
    )

    db.expire_all()
    assert db.get(MediaJob, failed_job_id).status == "completed"

    fenced_response = create_test_job(
        client,
        episode_id,
        asset["id"],
        job_type="video_processing",
        config={"operation": "convert", "output_format": "mp4"},
    )
    fenced_job_id = UUID(fenced_response.json()["id"])
    old_claim = claim_next_job(db, "integration-old-worker")
    assert old_claim is not None
    old_token = old_claim.lease_token
    old_claim.heartbeat_at = datetime.now(UTC) - timedelta(
        seconds=settings.WORKER_LEASE_TIMEOUT + 1
    )
    db.flush()
    assert recover_expired_jobs(db) == 1

    new_claim = claim_next_job(db, "integration-new-worker")
    assert new_claim is not None
    assert new_claim.id == fenced_job_id
    assert new_claim.lease_token != old_token

    old_temp = f"stale/{old_token.hex}.mp4"
    new_temp = f"stale/{new_claim.lease_token.hex}.mp4"
    for relative_path, content in ((old_temp, b"old"), (new_temp, b"new")):
        path = storage_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    final_path = new_claim.output_path
    assert final_path is not None
    assert complete_job_with_output(
        db,
        fenced_job_id,
        "integration-old-worker",
        old_token,
        old_temp,
        final_path,
    ) is False
    assert not (storage_root / final_path).exists()

    assert complete_job_with_output(
        db,
        fenced_job_id,
        "integration-new-worker",
        new_claim.lease_token,
        new_temp,
        final_path,
        {"integration": True},
    ) is True
    assert (storage_root / final_path).read_bytes() == b"new"
