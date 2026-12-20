from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    channel_name: str | None = Field(default=None, max_length=150)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    channel_name: str | None = Field(default=None, max_length=150)


class ProjectResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    channel_name: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
