import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Integer
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False, default="New Session")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages = relationship(
        "Message",
        back_populates="session",
        order_by="Message.created_at",
        cascade="all, delete-orphan",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    artifact_id = Column(String, ForeignKey("artifacts.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    session = relationship("Session", back_populates="messages")


class Artifact(Base):
    __tablename__ = "artifacts"

    id = Column(String, primary_key=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=False)
    type = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    scenes = Column(Text, nullable=True)
    meta_json = Column("metadata", Text, nullable=True)
    version = Column(Integer, default=1)
    parent_id = Column(String, ForeignKey("artifacts.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class UserProfile(Base):
    __tablename__ = "user_profile"

    id = Column(String, primary_key=True, default="default")
    vocabulary = Column(Text, nullable=False, default="{}")
    sentence_style = Column(Text, nullable=False, default="{}")
    transition_style = Column(Text, nullable=False, default="{}")
    deep_principles = Column(Text, nullable=False, default="[]")
    hook_patterns = Column(Text, nullable=False, default="{}")
    feedback_log = Column(Text, nullable=False, default="[]")
    last_updated = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
