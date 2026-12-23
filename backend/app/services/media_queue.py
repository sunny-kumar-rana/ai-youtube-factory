from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.asset import Asset
from app.models.media_job import MediaJob


def claim_next_job(
    db: Session,
    worker_id: str,
) -> MediaJob | None:
    """Atomically claim the highest-priority queued job."""

    now = datetime.now(UTC)

    priority_order = case(
        (MediaJob.priority == "urgent", 0),
        (MediaJob.priority == "high", 1),
        (MediaJob.priority == "normal", 2),
        (MediaJob.priority == "low", 3),
        else_=4,
    )

    job = db.scalar(
        select(MediaJob)
        .where(MediaJob.status == "queued")
        .order_by(
            priority_order,
            MediaJob.created_at,
            MediaJob.id,
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    if job is None:
        return None

    job.status = "running"
    job.worker_id = worker_id
    job.lease_token = uuid4()
    job.claimed_at = now
    job.heartbeat_at = now

    if job.started_at is None:
        job.started_at = now

    db.commit()
    db.refresh(job)

    return job


def _owned_job_filter(
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    now: datetime,
):
    """Return conditions proving current, unexpired lease ownership."""

    lease_cutoff = now - timedelta(seconds=settings.WORKER_LEASE_TIMEOUT)

    return (
        MediaJob.id == job_id,
        MediaJob.status == "running",
        MediaJob.worker_id == worker_id,
        MediaJob.lease_token == lease_token,
        MediaJob.heartbeat_at >= lease_cutoff,
    )


def heartbeat_job(
    db: Session,
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
) -> bool:
    """Renew a valid worker lease."""

    now = datetime.now(UTC)

    result = db.execute(
        update(MediaJob)
        .where(
            *_owned_job_filter(
                job_id,
                worker_id,
                lease_token,
                now,
            )
        )
        .values(
            heartbeat_at=now,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )

    db.commit()

    return result.rowcount == 1


def complete_job(
    db: Session,
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    result_metadata: dict | None = None,
) -> bool:
    """Complete a job and persist its asset metadata under the valid lease."""
    now = datetime.now(UTC)

    job = db.scalar(
        select(MediaJob)
        .where(
            *_owned_job_filter(
                job_id,
                worker_id,
                lease_token,
                now,
            )
        )
        .with_for_update()
    )

    if job is None:
        db.rollback()
        return False

    try:
        metadata = dict(result_metadata or {})
        asset = (
            db.get(Asset, job.asset_id)
            if job.asset_id is not None
            else None
        )

        if asset is not None and job.job_type == "metadata_extraction":
            asset_fields = (
                "file_size_bytes",
                "duration_seconds",
                "width",
                "height",
                "frame_rate",
                "video_codec",
                "audio_codec",
                "sample_rate",
                "audio_channels",
                "mime_type",
            )

            for field in asset_fields:
                if field in metadata and metadata[field] is not None:
                    setattr(asset, field, metadata[field])

            asset.metadata_extracted_at = now

        elif asset is not None and job.job_type == "checksum":
            checksum = metadata.get("checksum_sha256")
            if checksum is not None:
                asset.checksum_sha256 = checksum

            file_size = metadata.get("file_size_bytes")
            if file_size is not None:
                asset.file_size_bytes = file_size

        job.status = "completed"
        job.progress = 100
        job.result_metadata = metadata
        job.error_message = None
        job.completed_at = now
        job.heartbeat_at = None
        job.lease_token = None
        job.updated_at = now

        db.commit()
        return True

    except Exception:
        db.rollback()
        raise


def fail_job(
    db: Session,
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    error_message: str,
) -> bool:
    """Fail a job only while the worker owns a valid lease."""

    now = datetime.now(UTC)

    result = db.execute(
        update(MediaJob)
        .where(
            *_owned_job_filter(
                job_id,
                worker_id,
                lease_token,
                now,
            )
        )
        .values(
            status="failed",
            error_message=error_message,
            completed_at=now,
            heartbeat_at=None,
            lease_token=None,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )

    db.commit()

    return result.rowcount == 1


def recover_expired_jobs(
    db: Session,
    batch_size: int = 50,
) -> int:
    """Recover jobs abandoned by workers with expired leases."""

    now = datetime.now(UTC)
    lease_cutoff = now - timedelta(seconds=settings.WORKER_LEASE_TIMEOUT)

    expired_jobs = db.scalars(
        select(MediaJob)
        .where(
            MediaJob.status == "running",
            func.coalesce(
                MediaJob.heartbeat_at,
                MediaJob.claimed_at,
            )
            < lease_cutoff,
        )
        .order_by(MediaJob.heartbeat_at, MediaJob.created_at)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    ).all()

    for job in expired_jobs:
        job.heartbeat_at = None
        job.lease_token = None
        job.worker_id = None
        job.claimed_at = None

        job.error_message = "Worker lease expired"

        if job.retry_count < job.max_retries:
            job.retry_count += 1
            job.status = "queued"
            job.progress = 0
            job.started_at = None
            job.completed_at = None
            job.result_metadata = None
        else:
            job.status = "failed"
            job.completed_at = now

    db.commit()

    return len(expired_jobs)

def complete_job_with_output(
    db: Session,
    job_id: UUID,
    worker_id: str,
    lease_token: UUID,
    temp_output_path: str,
    final_output_path: str,
    result_metadata: dict | None = None,
) -> bool:
    from app.services.storage_paths import publish_output_file

    now = datetime.now(UTC)

    job = db.scalar(
        select(MediaJob)
        .where(
            *_owned_job_filter(
                job_id,
                worker_id,
                lease_token,
                now,
            )
        )
        .with_for_update()
    )

    if job is None:
        db.rollback()
        return False

    try:
        published_file = publish_output_file(
            temp_output_path,
            final_output_path,
        )

        metadata = dict(result_metadata or {})
        metadata["output_path"] = final_output_path
        metadata["output_size_bytes"] = published_file.stat().st_size

        job.status = "completed"
        job.progress = 100
        job.output_path = final_output_path
        job.result_metadata = metadata
        job.error_message = None
        job.completed_at = now
        job.heartbeat_at = None
        job.lease_token = None
        job.updated_at = now

        if job.job_type == "timeline_render":
            from app.models.asset import Asset
            from app.models.workflow import TimelineComposition

            asset = db.get(Asset, job.asset_id) if job.asset_id else None
            if asset is not None:
                asset.status = "ready"
                asset.file_size_bytes = published_file.stat().st_size
                asset.mime_type = "video/mp4"
                asset.duration_seconds = metadata.get("duration_seconds")
                asset.width = metadata.get("width")
                asset.height = metadata.get("height")
                asset.frame_rate = metadata.get("frame_rate")
                asset.video_codec = metadata.get("video_codec")
                asset.audio_codec = metadata.get("audio_codec")
            timeline_id = (job.config or {}).get("timeline_id")
            timeline = db.get(TimelineComposition, timeline_id) if timeline_id else None
            if timeline is not None:
                timeline.status = "rendered"

        db.commit()
        return True

    except Exception:
        db.rollback()
        raise
