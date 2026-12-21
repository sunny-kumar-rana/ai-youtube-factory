# ruff: noqa: B008

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.episode import Episode
from app.models.script import Script
from app.schemas.script import ScriptCreate, ScriptResponse, ScriptUpdate

router = APIRouter(tags=["Scripts"])


def get_next_version(db: Session, episode_id: UUID) -> int:
    current_version = db.scalar(
        select(func.max(Script.version)).where(Script.episode_id == episode_id)
    )
    return (current_version or 0) + 1


@router.post(
    "/episodes/{episode_id}/scripts",
    response_model=ScriptResponse,
    status_code=201,
)
def create_script(
    episode_id: UUID,
    script_data: ScriptCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create scripts for an archived episode",
        )

    script = Script(
        episode_id=episode_id,
        version=get_next_version(db, episode_id),
        **script_data.model_dump(),
    )

    db.add(script)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Script version conflict. Please retry.",
        ) from None

    db.refresh(script)
    return script


@router.get(
    "/episodes/{episode_id}/scripts",
    response_model=list[ScriptResponse],
)
def list_scripts(
    episode_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(Script).where(Script.episode_id == episode_id)

    if status:
        query = query.where(Script.status == status)

    query = query.order_by(Script.version.desc())
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get(
    "/scripts/{script_id}",
    response_model=ScriptResponse,
)
def get_script(
    script_id: UUID,
    db: Session = Depends(get_db),
):
    script = db.get(Script, script_id)

    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")

    return script


@router.patch(
    "/scripts/{script_id}",
    response_model=ScriptResponse,
)
def update_script(
    script_id: UUID,
    script_data: ScriptUpdate,
    db: Session = Depends(get_db),
):
    script = db.get(Script, script_id)

    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")

    if script.status != "draft":
        raise HTTPException(
            status_code=409,
            detail="Only draft scripts can be edited",
        )

    updates = script_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    if any(value is None for value in updates.values()):
        raise HTTPException(
            status_code=422,
            detail="Script title and content cannot be null",
        )

    for field, value in updates.items():
        setattr(script, field, value)

    db.commit()
    db.refresh(script)

    return script


@router.post(
    "/scripts/{script_id}/new-version",
    response_model=ScriptResponse,
    status_code=201,
)
def create_new_script_version(
    script_id: UUID,
    script_data: ScriptCreate,
    db: Session = Depends(get_db),
):
    previous_script = db.get(Script, script_id)

    if previous_script is None:
        raise HTTPException(status_code=404, detail="Script not found")

    episode = db.get(Episode, previous_script.episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create versions for an archived episode",
        )

    new_script = Script(
        episode_id=previous_script.episode_id,
        version=get_next_version(db, previous_script.episode_id),
        **script_data.model_dump(),
    )

    db.add(new_script)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Script version conflict. Please retry.",
        ) from None

    db.refresh(new_script)

    return new_script
