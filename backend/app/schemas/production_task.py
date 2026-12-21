from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TaskType = Literal[
    "research",
    "fact_check",
    "scripting",
    "narration",
    "visual_research",
    "editing",
    "subtitles",
    "thumbnail",
    "quality_control",
    "publishing",
    "other",
]

TaskStatus = Literal[
    "pending",
    "in_progress",
    "blocked",
    "completed",
    "cancelled",
]

TaskPriority = Literal["low", "normal", "high", "urgent"]


class ProductionTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    description: str | None = None
    task_type: TaskType
    priority: TaskPriority = "normal"
    assigned_to: str | None = Field(default=None, max_length=150)
    due_at: datetime | None = None


class ProductionTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None
    task_type: TaskType | None = None
    priority: TaskPriority | None = None
    assigned_to: str | None = Field(default=None, max_length=150)
    due_at: datetime | None = None

    @model_validator(mode="after")
    def validate_non_null_fields(self):
        for field in ("title", "task_type", "priority"):
            if getattr(self, field) is None and field in self.model_fields_set:
                raise ValueError(f"{field} cannot be null")
        return self


class ProductionTaskStatusUpdate(BaseModel):
    status: Literal[
        "pending",
        "in_progress",
        "blocked",
        "completed",
        "cancelled",
    ]


class ProductionTaskResponse(BaseModel):
    id: UUID
    episode_id: UUID
    title: str
    description: str | None
    task_type: TaskType
    status: TaskStatus
    priority: TaskPriority
    assigned_to: str | None
    due_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProductionProgressResponse(BaseModel):
    episode_id: UUID
    total_tasks: int
    pending: int
    in_progress: int
    blocked: int
    completed: int
    cancelled: int
    completion_percentage: float
