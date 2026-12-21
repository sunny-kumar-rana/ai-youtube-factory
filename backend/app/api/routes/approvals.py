# ruff: noqa: B008

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.approval import Approval
from app.models.asset import Asset
from app.models.episode import Episode
from app.models.script import Script
from app.schemas.approval import (
    ApprovalCreate,
    ApprovalDecisionUpdate,
    ApprovalResponse,
)

router = APIRouter(tags=["Approvals"])


@router.post(
    "/episodes/{episode_id}/approvals",
    response_model=ApprovalResponse,
    status_code=201,
)
def create_approval(
    episode_id: UUID,
    approval_data: ApprovalCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create approvals for an archived episode",
        )

    if approval_data.script_id is not None:
        script = db.get(Script, approval_data.script_id)

        if script is None:
            raise HTTPException(status_code=404, detail="Script not found")

        if script.episode_id != episode_id:
            raise HTTPException(
                status_code=400,
                detail="Script does not belong to this episode",
            )

    if approval_data.asset_id is not None:
        asset = db.get(Asset, approval_data.asset_id)

        if asset is None:
            raise HTTPException(status_code=404, detail="Asset not found")

        if asset.episode_id != episode_id:
            raise HTTPException(
                status_code=400,
                detail="Asset does not belong to this episode",
            )

    duplicate_query = select(Approval).where(
        Approval.episode_id == episode_id,
        Approval.stage == approval_data.stage,
        Approval.decision == "pending",
    )

    if approval_data.script_id is not None:
        duplicate_query = duplicate_query.where(
            Approval.script_id == approval_data.script_id
        )
    elif approval_data.asset_id is not None:
        duplicate_query = duplicate_query.where(
            Approval.asset_id == approval_data.asset_id
        )
    else:
        duplicate_query = duplicate_query.where(
            Approval.script_id.is_(None),
            Approval.asset_id.is_(None),
        )

    if db.scalar(duplicate_query):
        raise HTTPException(
            status_code=409,
            detail="A pending approval already exists for this item",
        )

    approval = Approval(
        episode_id=episode_id,
        stage=approval_data.stage,
        script_id=approval_data.script_id,
        asset_id=approval_data.asset_id,
        decision="pending",
    )

    db.add(approval)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A pending approval already exists for this item",
        ) from None

    db.refresh(approval)

    return approval


@router.get(
    "/episodes/{episode_id}/approvals",
    response_model=list[ApprovalResponse],
)
def list_approvals(
    episode_id: UUID,
    stage: str | None = Query(default=None),
    decision: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(Approval).where(Approval.episode_id == episode_id)

    if stage:
        query = query.where(Approval.stage == stage)

    if decision:
        query = query.where(Approval.decision == decision)

    query = query.order_by(Approval.created_at.desc())
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get(
    "/approvals/{approval_id}",
    response_model=ApprovalResponse,
)
def get_approval(
    approval_id: UUID,
    db: Session = Depends(get_db),
):
    approval = db.get(Approval, approval_id)

    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")

    return approval


@router.patch(
    "/approvals/{approval_id}/decision",
    response_model=ApprovalResponse,
)
def decide_approval(
    approval_id: UUID,
    decision_data: ApprovalDecisionUpdate,
    db: Session = Depends(get_db),
):
    result = db.execute(
        update(Approval)
        .where(
            Approval.id == approval_id,
            Approval.decision == "pending",
        )
        .values(
            decision=decision_data.decision,
            reviewer=decision_data.reviewer,
            comments=decision_data.comments,
            decided_at=datetime.now(UTC),
        )
        .returning(Approval.id)
    )

    updated_id = result.scalar_one_or_none()

    if updated_id is None:
        existing = db.get(Approval, approval_id)

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Approval not found",
            )

        raise HTTPException(
            status_code=409,
            detail="This approval has already been decided",
        )

    db.commit()

    approval = db.get(Approval, updated_id)
    return approval
