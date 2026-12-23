from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

TopicCategory = Literal[
    "hidden_systems_infrastructure",
    "forgotten_history",
    "unusual_inventions_engineering",
    "science_technology_mysteries",
    "extraordinary_places_communities",
    "ordinary_things_explained",
    "obscure_discoveries",
]

TopicStatus = Literal[
    "discovered",
    "shortlisted",
    "researching",
    "researched",
    "approved",
    "rejected",
]

ScoreCriterion = Literal[
    "curiosity",
    "international_relevance",
    "originality",
    "visual_storytelling",
    "researchability",
    "documentary_depth",
    "competition_saturation",
]


class TopicCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    category: TopicCategory
    summary: str | None = None
    source_url: HttpUrl | None = None
    source_publisher: str | None = Field(default=None, max_length=200)
    source_provider: str | None = Field(default=None, max_length=100)


class TopicResponse(BaseModel):
    id: UUID
    title: str
    normalized_title: str
    category: TopicCategory
    summary: str | None
    source_url: str | None
    source_publisher: str | None
    source_provider: str | None
    retrieved_at: datetime | None
    status: TopicStatus
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    score: "TopicScoreResponse | None" = None

    model_config = ConfigDict(from_attributes=True)


class TopicScoreResponse(BaseModel):
    id: UUID
    topic_id: UUID
    curiosity: float
    international_relevance: float
    originality: float
    visual_storytelling: float
    researchability: float
    documentary_depth: float
    competition_saturation: float
    final_score: float
    rationale: dict[str, str]
    scored_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TopicDiscoverRequest(BaseModel):
    feeds: list[HttpUrl] | None = Field(default=None, max_length=20)
    limit: int = Field(default=25, ge=1, le=100)


class TopicDiscoverResponse(BaseModel):
    provider: str
    discovered: int
    duplicates: int
    failures: list[str]
    topics: list[TopicResponse]


class TopicRejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class ResearchRequest(BaseModel):
    feeds: list[HttpUrl] | None = Field(default=None, max_length=20)
    limit: int = Field(default=25, ge=1, le=100)


class ResearchSourceResponse(BaseModel):
    id: UUID
    episode_id: UUID | None
    topic_id: UUID | None
    title: str
    url: str
    publisher: str | None
    author: str | None
    publication_date: datetime | None
    retrieved_at: datetime | None
    source_type: str
    verification_status: str
    extracted_content: str | None
    summary: str | None
    research_notes: str | None
    accessed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchResponse(BaseModel):
    source_count: int
    failures: list[str]
    dossier: "ResearchDossierResponse"


class ResearchDossierResponse(BaseModel):
    id: UUID
    topic_id: UUID
    topic_overview: str | None
    central_question: str | None
    historical_scientific_context: str | None
    important_facts: list[Any]
    supporting_evidence: list[Any]
    conflicting_evidence: list[Any]
    unverified_claims: list[Any]
    research_gaps: list[Any]
    narrative_angles: list[Any]
    visual_opportunities: list[Any]
    bibliography: list[Any]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


ClaimStatus = Literal[
    "unverified",
    "supported",
    "contradicted",
    "needs_further_research",
]


class ClaimCreate(BaseModel):
    claim_text: str = Field(min_length=3)
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)
    status: ClaimStatus = "unverified"
    verification_notes: str | None = None


class ClaimUpdate(BaseModel):
    status: ClaimStatus | None = None
    source_ids: list[UUID] | None = Field(default=None, max_length=20)
    verification_notes: str | None = None


class ClaimResponse(BaseModel):
    id: UUID
    topic_id: UUID
    claim_text: str
    status: ClaimStatus
    verification_notes: str | None
    source_ids: list[UUID]
    source_count: int
    single_source_warning: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


TopicResponse.model_rebuild()
ResearchResponse.model_rebuild()
