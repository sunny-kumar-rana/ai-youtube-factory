# ruff: noqa: B008
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.episode import Episode
from app.models.project import Project
from app.schemas.episode import EpisodeCreate, EpisodeResponse, EpisodeUpdate

router = APIRouter(tags=["Episodes"])


@router.post(
    "/projects/{project_id}/episodes",
    response_model=EpisodeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_episode(
    project_id: UUID,
    episode_data: EpisodeCreate,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create an episode under an archived project",
        )

    episode = Episode(
        project_id=project_id,
        **episode_data.model_dump(),
    )

    db.add(episode)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An episode with this slug already exists",
        )

    db.refresh(episode)
    return episode


@router.get(
    "/projects/{project_id}/episodes",
    response_model=list[EpisodeResponse],
)
def list_episodes(
    project_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    episode_status: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    query = select(Episode).where(Episode.project_id == project_id)

    if episode_status:
        query = query.where(Episode.status == episode_status)

    query = query.order_by(Episode.created_at.desc())
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get("/episodes/{episode_id}", response_model=EpisodeResponse)
def get_episode(
    episode_id: UUID,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    return episode


@router.patch("/episodes/{episode_id}", response_model=EpisodeResponse)
def update_episode(
    episode_id: UUID,
    episode_data: EpisodeUpdate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Archived episodes cannot be updated",
        )

    updates = episode_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    for field, value in updates.items():
        setattr(episode, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An episode with this slug already exists",
        )

    db.refresh(episode)
    return episode


@router.delete(
    "/episodes/{episode_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def archive_episode(
    episode_id: UUID,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Episode is already archived",
        )

    episode.status = "archived"
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
