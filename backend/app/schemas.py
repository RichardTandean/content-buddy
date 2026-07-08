from pydantic import BaseModel, Field
from datetime import datetime
from typing import Any


class SessionCreate(BaseModel):
    title: str = Field(default="New Session", max_length=255)


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    artifact_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    model_config = {"from_attributes": True}


class SessionDetailResponse(SessionResponse):
    messages: list[MessageResponse]


class ChatRequest(BaseModel):
    content: str = Field(..., min_length=1, description="User message — URL, request, or discussion")


class ArtifactResponse(BaseModel):
    id: str
    session_id: str
    type: str
    content: str
    scenes: dict | None = None
    metadata: dict | None = None
    version: int
    parent_id: str | None = None
    created_at: datetime


class ArtifactSummary(BaseModel):
    id: str
    type: str
    version: int
    parent_id: str | None = None
    topic: str | None = None
    hook_type: str | None = None
    created_at: datetime


class ProfileResponse(BaseModel):
    id: str
    vocabulary: dict[str, Any] = Field(default_factory=dict)
    sentence_style: dict[str, Any] = Field(default_factory=dict)
    transition_style: dict[str, Any] = Field(default_factory=dict)
    deep_principles: list[Any] = Field(default_factory=list)
    hook_patterns: dict[str, Any] = Field(default_factory=dict)
    feedback_log: list[Any] = Field(default_factory=list)
    last_updated: datetime | None = None


class ErrorResponse(BaseModel):
    error: str
    code: str
    detail: str | None = None

