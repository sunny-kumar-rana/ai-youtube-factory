from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ApprovalStage = Literal["research", "script", "final_video", "publishing"]

ApprovalDecision = Literal[
    "pending",
    "approved",
    "rejected",
    "changes_requested",
]


class ApprovalCreate(BaseModel):
    stage: ApprovalStage
    script_id: UUID | None = None
    asset_id: UUID | None = None

    @model_validator(mode="after")
    def validate_stage_reference(self):
        if self.stage == "script" and self.script_id is None:
            raise ValueError("Script approval requires script_id")

        if self.stage == "final_video" and self.asset_id is None:
            raise ValueError("Final video approval requires asset_id")

        if self.stage != "script" and self.script_id is not None:
            raise ValueError("script_id is only allowed for script approval")

        if self.stage != "final_video" and self.asset_id is not None:
            raise ValueError("asset_id is only allowed for final video approval")

        return self


class ApprovalDecisionUpdate(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    reviewer: str = Field(min_length=1, max_length=150)
    comments: str | None = None


class ApprovalResponse(BaseModel):
    id: UUID
    episode_id: UUID
    script_id: UUID | None
    asset_id: UUID | None
    stage: ApprovalStage
    decision: ApprovalDecision
    reviewer: str | None
    comments: str | None
    created_at: datetime
    decided_at: datetime | None

    model_config = ConfigDict(from_attributes=True)
