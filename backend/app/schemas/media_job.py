from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

MediaJobType = Literal[
    "metadata_extraction",
    "checksum",
    "audio_processing",
    "video_processing",
    "thumbnail_generation",
    "video_render",
    "timeline_render",
]

MediaJobStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
]

MediaJobPriority = Literal["low", "normal", "high", "urgent"]


class StrictConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MetadataExtractionConfig(StrictConfig):
    extract_video: bool = True
    extract_audio: bool = True


class ChecksumConfig(StrictConfig):
    pass


class AudioProcessingConfig(StrictConfig):
    operation: Literal["normalize", "convert"] = "normalize"
    output_format: Literal["wav", "mp3", "flac"] = "wav"


class VideoProcessingConfig(StrictConfig):
    operation: Literal["convert", "resize"] = "convert"
    output_format: Literal["mp4", "webm"] = "mp4"
    resolution: Literal["720p", "1080p"] = "1080p"


class ThumbnailGenerationConfig(StrictConfig):
    timestamp_seconds: float = Field(default=0, ge=0)
    width: int = Field(default=1280, ge=320, le=1920)
    height: int = Field(default=720, ge=180, le=1080)


class VideoRenderConfig(StrictConfig):
    resolution: Literal["720p", "1080p"] = "1080p"
    codec: Literal["h264"] = "h264"
    frame_rate: Literal[24, 25, 30] = 30
    preset: Literal["ultrafast", "fast", "medium"] = "medium"


class TimelineRenderConfig(StrictConfig):
    manifest: dict[str, Any]
    timeline_id: UUID | None = None
    resolution: Literal["1080p"] = "1080p"
    frame_rate: Literal[30] = 30
    preset: Literal["ultrafast", "fast", "medium"] = "medium"


CONFIG_MODELS = {
    "metadata_extraction": MetadataExtractionConfig,
    "checksum": ChecksumConfig,
    "audio_processing": AudioProcessingConfig,
    "video_processing": VideoProcessingConfig,
    "thumbnail_generation": ThumbnailGenerationConfig,
    "video_render": VideoRenderConfig,
    "timeline_render": TimelineRenderConfig,
}


def normalize_media_job_config(
    job_type: str,
    config: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate a job config and materialize all declared defaults."""
    config_model = CONFIG_MODELS[job_type]
    return config_model.model_validate(config or {}).model_dump()


def materialize_media_job_config(
    job_type: str,
    config: dict[str, Any] | None,
) -> dict[str, Any]:
    """Add declared defaults without changing processor-level validation errors."""
    defaults = CONFIG_MODELS[job_type]().model_dump()
    defaults.update(config or {})
    return defaults


class MediaJobCreate(BaseModel):
    asset_id: UUID
    job_type: MediaJobType
    priority: MediaJobPriority = "normal"
    output_path: str | None = None
    config: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_job_config(self):
        self.config = normalize_media_job_config(self.job_type, self.config)

        return self


class MediaJobResponse(BaseModel):
    id: UUID
    episode_id: UUID
    asset_id: UUID | None
    job_type: MediaJobType
    status: MediaJobStatus
    priority: MediaJobPriority
    progress: int
    config: dict[str, Any] | None
    result_metadata: dict[str, Any] | None
    error_message: str | None
    retry_count: int
    max_retries: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
