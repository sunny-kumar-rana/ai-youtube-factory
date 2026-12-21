from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ScriptStatus = Literal["draft", "in_review", "approved", "rejected"]


class ScriptCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    content: str = Field(min_length=1)


class ScriptUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    content: str | None = Field(default=None, min_length=1)


class ScriptResponse(BaseModel):
    id: UUID
    episode_id: UUID
    version: int
    title: str
    content: str
    status: ScriptStatus
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
