# ruff: noqa: B008
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.asset import Asset
from app.models.episode import Episode
from app.models.media_job import MediaJob
from app.schemas.media_job import (
    MediaJobCreate,
    MediaJobPriority,
    MediaJobResponse,
    MediaJobStatus,
    MediaJobType,
    normalize_media_job_config,
)
from app.services.storage_paths import generate_output_path

router = APIRouter(tags=["Media Jobs"])


def get_media_job_or_404(db: Session, job_id: UUID) -> MediaJob:
    job = db.get(MediaJob, job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Media job not found")

    return job


@router.post(
    "/episodes/{episode_id}/media-jobs",
    response_model=MediaJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_media_job(
    episode_id: UUID,
    job_data: MediaJobCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create media jobs under an archived episode",
        )

    asset = db.get(Asset, job_data.asset_id)

    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    if asset.episode_id != episode_id:
        raise HTTPException(
            status_code=409,
            detail="Asset does not belong to this episode",
        )

    if asset.status in {"archived", "rejected"}:
        raise HTTPException(
            status_code=409,
            detail="Cannot process an archived or rejected asset",
        )

    if not asset.storage_path:
        raise HTTPException(
            status_code=409,
            detail="Asset does not have a storage path",
        )

    job = MediaJob(
        id=uuid4(),
        episode_id=episode_id,
        asset_id=asset.id,
        job_type=job_data.job_type,
        priority=job_data.priority,
        input_path=asset.storage_path,
        config=job_data.config,
    )
    try:
        job.output_path = generate_output_path(
            job.id,
            job.job_type,
            job.config,
            job_data.output_path,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    db.add(job)
    db.commit()
    db.refresh(job)

    return job


@router.get(
    "/episodes/{episode_id}/media-jobs",
    response_model=list[MediaJobResponse],
)
def list_media_jobs(
    episode_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    job_type: MediaJobType | None = Query(default=None),
    job_status: MediaJobStatus | None = Query(default=None, alias="status"),
    priority: MediaJobPriority | None = Query(default=None),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(MediaJob).where(MediaJob.episode_id == episode_id)

    if job_type:
        query = query.where(MediaJob.job_type == job_type)

    if job_status:
        query = query.where(MediaJob.status == job_status)

    if priority:
        query = query.where(MediaJob.priority == priority)

    query = query.order_by(
        MediaJob.created_at.desc(),
        MediaJob.id,
    )
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get(
    "/media-jobs/{job_id}",
    response_model=MediaJobResponse,
)
def get_media_job(
    job_id: UUID,
    db: Session = Depends(get_db),
):
    return get_media_job_or_404(db, job_id)


@router.post(
    "/media-jobs/{job_id}/cancel",
    response_model=MediaJobResponse,
)
def cancel_media_job(
    job_id: UUID,
    db: Session = Depends(get_db),
):
    job = db.scalar(select(MediaJob).where(MediaJob.id == job_id).with_for_update())

    if job is None:
        raise HTTPException(status_code=404, detail="Media job not found")

    if job.status != "queued":
        raise HTTPException(
            status_code=409,
            detail="Only queued media jobs can be cancelled",
        )

    job.status = "cancelled"
    job.completed_at = datetime.now(UTC)

    db.commit()
    db.refresh(job)

    return job


@router.post(
    "/media-jobs/{job_id}/retry",
    response_model=MediaJobResponse,
)
def retry_media_job(
    job_id: UUID,
    db: Session = Depends(get_db),
):
    job = db.scalar(
        select(MediaJob)
        .where(MediaJob.id == job_id)
        .with_for_update()
    )

    if job is None:
        raise HTTPException(status_code=404, detail="Media job not found")

    if job.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Only failed media jobs can be retried",
        )

    if job.retry_count >= job.max_retries:
        raise HTTPException(
            status_code=409,
            detail="Media job has reached its maximum retry limit",
        )

    asset = db.get(Asset, job.asset_id) if job.asset_id else None

    if asset is None or not asset.storage_path:
        raise HTTPException(
            status_code=409,
            detail="Cannot retry: associated asset or storage path is missing",
        )

    if asset.status in {"archived", "rejected"}:
        raise HTTPException(
            status_code=409,
            detail="Cannot retry: associated asset is archived or rejected",
        )

    job.retry_count += 1
    job.status = "queued"
    job.config = normalize_media_job_config(job.job_type, job.config)
    job.progress = 0
    job.error_message = None
    job.started_at = None
    job.completed_at = None
    job.input_path = asset.storage_path
    if job.job_type in {
        "audio_processing",
        "video_processing",
        "thumbnail_generation",
        "video_render",
    }:
        try:
            job.output_path = generate_output_path(
                job.id,
                job.job_type,
                job.config,
                attempt=job.retry_count,
            )
        except (FileExistsError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    job.result_metadata = None
    job.worker_id = None
    job.claimed_at = None
    job.heartbeat_at = None
    job.lease_token = None

    db.commit()
    db.refresh(job)

    return job
