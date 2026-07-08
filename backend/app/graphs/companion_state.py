from __future__ import annotations

from typing import TypedDict, Annotated
from langgraph.graph.message import add_messages
from dataclasses import dataclass, field


@dataclass
class Artifact:
    id: str
    type: str
    content: str
    scenes: dict | None = None
    metadata: dict | None = None
    version: int = 1
    parent_id: str | None = None
    created_at: str = ""


@dataclass
class UserProfile:
    vocabulary: dict = field(default_factory=dict)
    sentence_style: dict = field(default_factory=dict)
    transition_style: dict = field(default_factory=dict)
    deep_principles: list = field(default_factory=list)
    hook_patterns: dict = field(default_factory=dict)
    feedback_log: list = field(default_factory=list)


class CompanionState(TypedDict, total=False):
    messages: Annotated[list, add_messages]

    session_id: str

    current_artifact: Artifact | None
    session_topic: str
    session_summary: str
    user_profile: UserProfile

    perceived_intent: dict
    strategy: str

    retrieved_chunks: list[dict]
    knowledge_context: str

    pending_reflections: list[dict]
