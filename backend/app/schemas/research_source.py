from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

VerificationStatus = Literal[
    "unverified",
    "verified",
    "rejected",
]


class ResearchSourceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=1)
    publisher: str | None = Field(default=None, max_length=200)
    research_notes: str | None = None


class ResearchSourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    url: str | None = Field(default=None, min_length=1)
    publisher: str | None = Field(default=None, max_length=200)
    research_notes: str | None = None
    verification_status: VerificationStatus | None = None


class ResearchSourceResponse(BaseModel):
    id: UUID
    episode_id: UUID
    title: str
    url: str
    publisher: str | None
    verification_status: str
    research_notes: str | None
    accessed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
