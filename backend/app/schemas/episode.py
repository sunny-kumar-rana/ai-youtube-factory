from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EpisodeStatus = Literal[
    "idea",
    "research",
    "scripting",
    "production",
    "completed",
    "archived",
]


class EpisodeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    slug: str = Field(min_length=1, max_length=280)
    synopsis: str | None = None
    target_duration_seconds: int | None = Field(default=None, gt=0)


class EpisodeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    slug: str | None = Field(default=None, min_length=1, max_length=280)
    synopsis: str | None = None
    target_duration_seconds: int | None = Field(default=None, gt=0)
    status: EpisodeStatus | None = None


class EpisodeResponse(BaseModel):
    id: UUID
    project_id: UUID
    title: str
    slug: str
    synopsis: str | None
    target_duration_seconds: int | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
