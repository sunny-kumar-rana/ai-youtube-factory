# ruff: noqa: B008

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.episode import Episode
from app.models.research_source import ResearchSource
from app.schemas.research_source import (
    ResearchSourceCreate,
    ResearchSourceResponse,
    ResearchSourceUpdate,
)

router = APIRouter(tags=["Research Sources"])


@router.post(
    "/episodes/{episode_id}/research-sources",
    response_model=ResearchSourceResponse,
    status_code=201,
)
def create_research_source(
    episode_id: UUID,
    source_data: ResearchSourceCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot add research to an archived episode",
        )

    source = ResearchSource(
        episode_id=episode_id,
        retrieved_at=datetime.now(UTC),
        accessed_at=datetime.now(UTC),
        **source_data.model_dump(),
    )

    db.add(source)
    db.commit()
    db.refresh(source)

    return source


@router.get(
    "/episodes/{episode_id}/research-sources",
    response_model=list[ResearchSourceResponse],
)
def list_research_sources(
    episode_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    verification_status: str | None = Query(
        default=None,
        alias="status",
    ),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(ResearchSource).where(ResearchSource.episode_id == episode_id)

    if verification_status:
        query = query.where(ResearchSource.verification_status == verification_status)

    query = query.order_by(ResearchSource.created_at.desc())
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get(
    "/research-sources/{source_id}",
    response_model=ResearchSourceResponse,
)
def get_research_source(
    source_id: UUID,
    db: Session = Depends(get_db),
):
    source = db.get(ResearchSource, source_id)

    if source is None:
        raise HTTPException(status_code=404, detail="Research source not found")

    return source


@router.patch(
    "/research-sources/{source_id}",
    response_model=ResearchSourceResponse,
)
def update_research_source(
    source_id: UUID,
    source_data: ResearchSourceUpdate,
    db: Session = Depends(get_db),
):
    source = db.get(ResearchSource, source_id)

    if source is None:
        raise HTTPException(status_code=404, detail="Research source not found")

    updates = source_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    for field, value in updates.items():
        setattr(source, field, value)

    db.commit()
    db.refresh(source)

    return source
