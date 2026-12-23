# ruff: noqa: B008
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.asset import Asset
from app.models.episode import Episode
from app.schemas.asset import (
    AssetCreate,
    AssetLicenseReview,
    AssetResponse,
    AssetStatus,
    AssetType,
    AssetUpdate,
    LicenseStatus,
)
from app.services.storage_paths import resolve_input_path, resolve_output_path

router = APIRouter(tags=["Assets"])
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
ALLOWED_MEDIA_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3", ".flac", ".ogg", ".m4a"}


@router.post(
    "/episodes/{episode_id}/assets/upload",
    response_model=AssetResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_asset(
    episode_id: UUID,
    request: Request,
    name: str = Query(min_length=1, max_length=250),
    asset_type: AssetType = Query(),
    filename: str = Query(min_length=1, max_length=250),
    source_url: str | None = Query(default=None),
    license_type: str | None = Query(default=None, max_length=100),
    license_url: str | None = Query(default=None),
    attribution: str | None = Query(default=None),
    license_notes: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")
    if episode.status == "archived":
        raise HTTPException(status_code=409, detail="Cannot upload assets to an archived episode")
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported media extension")
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Media upload exceeds the 2 GB limit")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid content length") from exc
    relative_path = f"assets/{uuid4().hex}{extension}"
    output_path = None
    try:
        output_path = resolve_output_path(relative_path)
        size = 0
        with output_path.open("xb") as output:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Media upload exceeds the 2 GB limit")
                output.write(chunk)
        if size == 0:
            raise HTTPException(status_code=422, detail="Uploaded media file is empty")
        asset = Asset(
            episode_id=episode_id,
            name=name,
            asset_type=asset_type,
            storage_path=relative_path,
            source_url=source_url,
            license_type=license_type,
            license_url=license_url,
            attribution=attribution,
            license_notes=license_notes,
            status="pending",
            license_status="unverified",
            file_size_bytes=size,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return asset
    except HTTPException:
        if output_path:
            output_path.unlink(missing_ok=True)
        raise
    except Exception:
        if output_path:
            output_path.unlink(missing_ok=True)
        db.rollback()
        raise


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


@router.post("/assets/{asset_id}/verify-license", response_model=AssetResponse)
def verify_asset_license(
    asset_id: UUID,
    review: AssetLicenseReview,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if not review.confirmed:
        raise HTTPException(status_code=409, detail="Licence verification was not confirmed")
    if not asset.license_type:
        raise HTTPException(status_code=409, detail="Record the licence type before verification")
    if not asset.storage_path:
        raise HTTPException(status_code=409, detail="A local media file is required before marking an asset ready")
    try:
        media_path = resolve_input_path(asset.storage_path)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="The registered media file is missing or unsafe") from exc
    if media_path.stat().st_size == 0:
        raise HTTPException(status_code=409, detail="Empty media files cannot be marked ready")
    asset.license_status = "verified"
    asset.status = "ready"
    review_entry = f"Reviewed by {review.reviewer}"
    if review.notes:
        review_entry += f": {review.notes}"
    asset.license_notes = "\n".join(filter(None, (asset.license_notes, review_entry)))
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
