# ruff: noqa: B008
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.asset import Asset
from app.models.episode import Episode
from app.schemas.asset import (
    AssetCreate,
    AssetResponse,
    AssetStatus,
    AssetType,
    AssetUpdate,
    LicenseStatus,
)

router = APIRouter(tags=["Assets"])


@router.post(
    "/episodes/{episode_id}/assets",
    response_model=AssetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_asset(
    episode_id: UUID,
    asset_data: AssetCreate,
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    if episode.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Cannot create assets under an archived episode",
        )

    asset = Asset(
        episode_id=episode_id,
        **asset_data.model_dump(),
    )

    db.add(asset)
    db.commit()
    db.refresh(asset)

    return asset


@router.get(
    "/episodes/{episode_id}/assets",
    response_model=list[AssetResponse],
)
def list_assets(
    episode_id: UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    asset_type: AssetType | None = Query(default=None),
    asset_status: AssetStatus | None = Query(default=None, alias="status"),
    license_status: LicenseStatus | None = Query(default=None),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)

    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")

    query = select(Asset).where(Asset.episode_id == episode_id)

    if asset_type:
        query = query.where(Asset.asset_type == asset_type)

    if asset_status:
        query = query.where(Asset.status == asset_status)

    if license_status:
        query = query.where(Asset.license_status == license_status)

    query = query.order_by(Asset.created_at.desc())
    query = query.offset(skip).limit(limit)

    return db.scalars(query).all()


@router.get("/assets/{asset_id}", response_model=AssetResponse)
def get_asset(
    asset_id: UUID,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    return asset


@router.patch("/assets/{asset_id}", response_model=AssetResponse)
def update_asset(
    asset_id: UUID,
    asset_data: AssetUpdate,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    if asset.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Archived assets cannot be updated",
        )

    updates = asset_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    for field in ("name", "asset_type", "license_status", "status"):
        if field in updates and updates[field] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null",
            )

    if updates.get("status") == "archived":
        raise HTTPException(
            status_code=400,
            detail="Use the archive endpoint to archive an asset",
        )

    effective_license_type = updates.get("license_type", asset.license_type)
    effective_license_status = updates.get("license_status", asset.license_status)
    effective_status = updates.get("status", asset.status)

    if effective_license_status == "verified" and not effective_license_type:
        raise HTTPException(
            status_code=409,
            detail="A licence type is required before verifying licensing",
        )

    if effective_status == "ready":
        if effective_license_status != "verified":
            raise HTTPException(
                status_code=409,
                detail="Asset licensing must be verified before marking it ready",
            )

        if not effective_license_type:
            raise HTTPException(
                status_code=409,
                detail="A licence type is required before marking an asset ready",
            )

    for field, value in updates.items():
        setattr(asset, field, value)

    db.commit()
    db.refresh(asset)

    return asset


@router.delete(
    "/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def archive_asset(
    asset_id: UUID,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    if asset.status == "archived":
        raise HTTPException(
            status_code=409,
            detail="Asset is already archived",
        )

    asset.status = "archived"
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
