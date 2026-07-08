import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.artifact_store import get_artifact_by_id, list_artifacts_by_session

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])


def _serialize(artifact) -> dict:
    scenes = None
    if artifact.scenes:
        try:
            scenes = json.loads(artifact.scenes)
        except (json.JSONDecodeError, TypeError):
            scenes = None

    metadata = None
    if artifact.meta_json:
        try:
            metadata = json.loads(artifact.meta_json)
        except (json.JSONDecodeError, TypeError):
            metadata = None

    return {
        "id": artifact.id,
        "session_id": artifact.session_id,
        "type": artifact.type,
        "content": artifact.content,
        "scenes": scenes,
        "metadata": metadata,
        "version": artifact.version,
        "parent_id": artifact.parent_id,
        "created_at": artifact.created_at.isoformat() if artifact.created_at else None,
    }


def _summarize(artifact) -> dict:
    metadata = None
    if artifact.meta_json:
        try:
            metadata = json.loads(artifact.meta_json)
        except (json.JSONDecodeError, TypeError):
            metadata = None

    return {
        "id": artifact.id,
        "type": artifact.type,
        "version": artifact.version,
        "parent_id": artifact.parent_id,
        "topic": (metadata or {}).get("topic"),
        "hook_type": (metadata or {}).get("hook_type"),
        "created_at": artifact.created_at.isoformat() if artifact.created_at else None,
    }


@router.get("/{artifact_id}")
async def get_artifact(artifact_id: str, db: AsyncSession = Depends(get_db)):
    artifact = await get_artifact_by_id(db, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact tidak ditemukan")
    return _serialize(artifact)


@router.get("/by-session/{session_id}")
async def list_by_session(session_id: str, db: AsyncSession = Depends(get_db)):
    artifacts = await list_artifacts_by_session(db, session_id)
    return {"artifacts": [_summarize(a) for a in artifacts]}
