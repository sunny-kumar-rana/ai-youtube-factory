from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AssetType = Literal[
    "narration",
    "music",
    "sound_effect",
    "footage",
    "image",
    "map",
    "diagram",
    "motion_graphic",
    "thumbnail",
    "final_video",
]

AssetStatus = Literal["pending", "ready", "rejected", "archived"]

LicenseStatus = Literal["unverified", "verified", "rejected", "not_applicable"]


class AssetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=250)
    asset_type: AssetType
    storage_path: str | None = None
    source_url: str | None = None
    license_type: str | None = Field(default=None, max_length=100)
    license_url: str | None = None
    attribution: str | None = None
    license_notes: str | None = None


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=250)
    asset_type: AssetType | None = None
    storage_path: str | None = None
    source_url: str | None = None
    license_type: str | None = Field(default=None, max_length=100)
    license_url: str | None = None
    attribution: str | None = None
    license_notes: str | None = None
    license_status: LicenseStatus | None = None
    status: AssetStatus | None = None


class AssetLicenseReview(BaseModel):
    reviewer: str = Field(min_length=1, max_length=150)
    confirmed: bool
    notes: str | None = None


class AssetResponse(BaseModel):
    id: UUID
    episode_id: UUID
    name: str
    asset_type: AssetType
    storage_path: str | None
    source_url: str | None
    license_type: str | None
    license_url: str | None
    attribution: str | None
    license_notes: str | None
    license_status: LicenseStatus
    status: AssetStatus
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
