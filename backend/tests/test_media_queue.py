from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from test_media_jobs import (
    create_test_asset,
    create_test_episode,
    create_test_job,
)

from app.core.config import settings
from app.models.asset import Asset
from app.models.media_job import MediaJob
from app.services.media_queue import (
    claim_next_job,
    complete_job,
    complete_job_with_output,
    fail_job,
    heartbeat_job,
    recover_expired_jobs,
)
from app.services.storage_paths import publish_output_file


def create_queue_job(
    client,
    priority="normal",
    job_type="metadata_extraction",
):
    episode_id = create_test_episode(client)
    asset = create_test_asset(client, episode_id)
    job = create_test_job(
        client,
        episode_id,
        asset["id"],
        priority=priority,
        job_type=job_type,
    )
    return UUID(str(job.json()["id"]))


def expire_job(db, job):
    job.heartbeat_at = datetime.now(UTC) - timedelta(
        seconds=settings.WORKER_LEASE_TIMEOUT + 10
    )
    db.flush()


def test_claim_respects_priority(client, db):
    create_queue_job(client, priority="low")
    create_queue_job(client, priority="normal")
    urgent_id = create_queue_job(client, priority="urgent")

    job = claim_next_job(db, "worker-priority-test")

    assert job is not None
    assert job.id == urgent_id
    assert job.status == "running"


def test_claim_sets_worker_lease(client, db):
    job_id = create_queue_job(client)

    job = claim_next_job(db, "worker-lease-test")

    assert job is not None
    assert job.id == job_id
    assert job.status == "running"
    assert job.worker_id == "worker-lease-test"
    assert job.lease_token is not None
    assert job.claimed_at is not None
    assert job.heartbeat_at is not None


def test_claim_does_not_claim_same_job_twice(client, db):
    create_queue_job(client)

    first = claim_next_job(db, "worker-one")
    second = claim_next_job(db, "worker-two")

    assert first is not None
    assert second is None


def test_heartbeat_requires_valid_lease(client, db):
    create_queue_job(client)
    job = claim_next_job(db, "worker-heartbeat")

    assert job is not None

    assert heartbeat_job(
        db,
        job.id,
        "worker-heartbeat",
        job.lease_token,
    )

    assert not heartbeat_job(
        db,
        job.id,
        "worker-heartbeat",
        uuid4(),
    )


def test_complete_job_requires_valid_lease(client, db):
    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-complete")

    assert job is not None
    assert job.id == job_id

    completed = complete_job(
        db,
        job.id,
        "worker-complete",
        job.lease_token,
        result_metadata={"test": True},
    )

    assert completed is True

    saved_job = db.get(MediaJob, job.id)
    assert saved_job.status == "completed"
    assert saved_job.progress == 100
    assert saved_job.result_metadata == {"test": True}
    assert saved_job.heartbeat_at is None
    assert saved_job.lease_token is None

    assert not heartbeat_job(
        db,
        job.id,
        "worker-complete",
        job.lease_token,
    )


def test_fail_job_requires_valid_lease(client, db):
    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-failure")

    assert job is not None
    assert job.id == job_id

    failed = fail_job(
        db,
        job.id,
        "worker-failure",
        job.lease_token,
        "Test processing failure",
    )

    assert failed is True

    saved_job = db.get(MediaJob, job.id)
    assert saved_job.status == "failed"
    assert saved_job.error_message == "Test processing failure"
    assert saved_job.completed_at is not None
    assert saved_job.heartbeat_at is None
    assert saved_job.lease_token is None


def test_expired_lease_requeues_job(client, db):
    job_id = create_queue_job(client, job_type="video_processing")
    job = claim_next_job(db, "worker-expired")

    assert job is not None
    assert job.id == job_id

    original_retry_count = job.retry_count
    expire_job(db, job)

    recovered = recover_expired_jobs(db)

    assert recovered == 1

    saved_job = db.get(MediaJob, job_id)
    assert saved_job.status == "queued"
    assert saved_job.retry_count == original_retry_count + 1
    assert saved_job.worker_id is None
    assert saved_job.lease_token is None
    assert saved_job.heartbeat_at is None
    assert saved_job.error_message == "Worker lease expired"
    assert saved_job.input_path == "footage/test.mp4"
    assert saved_job.output_path == f"media_jobs/{job_id}.mp4"

    reclaimed = claim_next_job(db, "worker-recovered")
    assert reclaimed is not None
    assert reclaimed.input_path == "footage/test.mp4"
    assert reclaimed.output_path == f"media_jobs/{job_id}.mp4"


def test_expired_lease_cannot_be_completed(client, db):
    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-stale")

    assert job is not None
    assert job.id == job_id

    old_token = job.lease_token
    expire_job(db, job)

    completed = complete_job(
        db,
        job.id,
        "worker-stale",
        old_token,
    )

    assert completed is False

    saved_job = db.get(MediaJob, job_id)
    assert saved_job.status == "running"


def test_expired_job_fails_after_retry_limit(client, db):
    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-retry-limit")

    assert job is not None
    assert job.id == job_id

    job.retry_count = job.max_retries
    expire_job(db, job)

    recovered = recover_expired_jobs(db)

    assert recovered == 1

    saved_job = db.get(MediaJob, job_id)
    assert saved_job.status == "failed"
    assert saved_job.retry_count == saved_job.max_retries
    assert saved_job.completed_at is not None
    assert saved_job.lease_token is None

def test_complete_job_publishes_output(
    client, db, tmp_path, monkeypatch
):
    root = tmp_path / "storage"
    root.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-publish")

    assert job is not None
    assert job.id == job_id

    temp_path = f"renders/temp-{job.lease_token.hex}.mp4"
    final_path = "renders/final.mp4"

    temp_file = root / temp_path
    temp_file.parent.mkdir(parents=True)
    temp_file.write_bytes(b"test video")

    completed = complete_job_with_output(
        db,
        job.id,
        "worker-publish",
        job.lease_token,
        temp_path,
        final_path,
        {"codec": "h264"},
    )

    assert completed is True
    assert (root / final_path).read_bytes() == b"test video"
    assert not temp_file.exists()

    saved_job = db.get(MediaJob, job.id)
    assert saved_job.status == "completed"
    assert saved_job.output_path == final_path
    assert saved_job.result_metadata["codec"] == "h264"
    assert saved_job.result_metadata["output_path"] == final_path


def test_stale_worker_cannot_publish_output(
    client, db, tmp_path, monkeypatch
):
    root = tmp_path / "storage"
    root.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-stale-publish")

    assert job is not None
    assert job.id == job_id

    temp_path = f"renders/temp-{job.lease_token.hex}.mp4"
    final_path = "renders/final.mp4"

    temp_file = root / temp_path
    temp_file.parent.mkdir(parents=True)
    temp_file.write_bytes(b"stale video")

    old_token = job.lease_token
    expire_job(db, job)

    completed = complete_job_with_output(
        db,
        job.id,
        "worker-stale-publish",
        old_token,
        temp_path,
        final_path,
    )

    assert completed is False
    assert not (root / final_path).exists()
    assert temp_file.exists()


def test_output_collision_does_not_overwrite_existing_file(
    client, db, tmp_path, monkeypatch
):
    root = tmp_path / "storage"
    root.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    job_id = create_queue_job(client)
    job = claim_next_job(db, "worker-collision")

    assert job is not None
    assert job.id == job_id

    temp_path = f"renders/temp-{job.lease_token.hex}.mp4"
    final_path = "renders/final.mp4"

    temp_file = root / temp_path
    temp_file.parent.mkdir(parents=True)
    temp_file.write_bytes(b"new video")

    final_file = root / final_path
    final_file.write_bytes(b"existing video")

    with pytest.raises(FileExistsError):
        complete_job_with_output(
            db,
            job.id,
            "worker-collision",
            job.lease_token,
            temp_path,
            final_path,
        )

    assert final_file.read_bytes() == b"existing video"
    assert temp_file.exists()


def test_output_publication_is_idempotent_after_database_retry(
    client, db, tmp_path, monkeypatch
):
    root = tmp_path / "storage"
    root.mkdir()
    monkeypatch.setattr(settings, "STORAGE_ROOT", root)

    create_queue_job(client, job_type="video_processing")
    job = claim_next_job(db, "worker-idempotent-publish")
    assert job is not None

    temp_path = f"renders/temp-{job.lease_token.hex}.mp4"
    final_path = "renders/final.mp4"
    temp_file = root / temp_path
    temp_file.parent.mkdir(parents=True)
    temp_file.write_bytes(b"same video")

    first = complete_job_with_output(
        db,
        job.id,
        "worker-idempotent-publish",
        job.lease_token,
        temp_path,
        final_path,
    )
    assert first is True

    # A second publication attempt must not overwrite or fail on the existing
    # identical final file.
    second_temp = root / "renders" / "retry-temp.mp4"
    second_temp.write_bytes(b"same video")
    published = publish_output_file("renders/retry-temp.mp4", final_path)
    assert published == root / final_path
    assert (root / final_path).read_bytes() == b"same video"


def test_complete_metadata_extraction_updates_asset(client, db):
    job_id = create_queue_job(client, job_type="metadata_extraction")
    job = db.get(MediaJob, job_id)
    assert job is not None

    asset = db.get(Asset, job.asset_id)
    assert asset is not None

    claimed = claim_next_job(db, "worker-metadata-test")
    assert claimed is not None
    assert claimed.id == job_id

    metadata = {
        "file_size_bytes": 1144706,
        "duration_seconds": 5.0,
        "width": 640,
        "height": 360,
        "frame_rate": 24.0,
        "video_codec": "h264",
        "audio_codec": "aac",
        "mime_type": "video/mp4",
        "sample_rate": 48000,
        "audio_channels": 1,
    }

    assert complete_job(
        db,
        job_id,
        "worker-metadata-test",
        claimed.lease_token,
        result_metadata=metadata,
    )

    db.refresh(asset)
    db.refresh(claimed)

    for field, expected in metadata.items():
        assert getattr(asset, field) == expected

    assert asset.metadata_extracted_at is not None
    assert claimed.status == "completed"
    assert claimed.result_metadata == metadata
def test_complete_checksum_updates_asset(client, db):
    job_id = create_queue_job(client, job_type="checksum")
    job = db.get(MediaJob, job_id)
    assert job is not None

    asset = db.get(Asset, job.asset_id)
    assert asset is not None

    claimed = claim_next_job(db, "worker-checksum-test")
    assert claimed is not None
    assert claimed.id == job_id

    checksum = "a" * 64
    metadata = {
        "checksum_sha256": checksum,
        "file_size_bytes": 123456,
    }

    assert complete_job(
        db,
        job_id,
        "worker-checksum-test",
        claimed.lease_token,
        result_metadata=metadata,
    )

    db.refresh(asset)
    db.refresh(claimed)

    assert asset.checksum_sha256 == checksum
    assert asset.file_size_bytes == 123456
    assert claimed.status == "completed"
    assert claimed.result_metadata == metadata
