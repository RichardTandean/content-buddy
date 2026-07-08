import json
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Artifact


async def save_artifact(
    db: AsyncSession,
    artifact_id: str,
    session_id: str,
    content: str,
    type_: str = "script",
    scenes: dict | None = None,
    metadata: dict | None = None,
    version: int = 1,
    parent_id: str | None = None,
):
    artifact = Artifact(
        id=artifact_id,
        session_id=session_id,
        type=type_,
        content=content,
        scenes=json.dumps(scenes) if scenes else None,
        meta_json=json.dumps(metadata) if metadata else None,
        version=version,
        parent_id=parent_id,
    )
    db.add(artifact)
    await db.commit()


async def get_latest_artifact(
    db: AsyncSession, session_id: str, type_: str = "script"
) -> Artifact | None:
    result = await db.execute(
        select(Artifact)
        .where(Artifact.session_id == session_id, Artifact.type == type_)
        .order_by(Artifact.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_artifact_by_id(db: AsyncSession, artifact_id: str) -> Artifact | None:
    result = await db.execute(
        select(Artifact).where(Artifact.id == artifact_id)
    )
    return result.scalar_one_or_none()


async def list_artifacts_by_session(
    db: AsyncSession, session_id: str, type_: str = "script"
) -> list[Artifact]:
    result = await db.execute(
        select(Artifact)
        .where(Artifact.session_id == session_id, Artifact.type == type_)
        .order_by(Artifact.created_at.desc())
    )
    return list(result.scalars().all())


async def create_new_version(
    db: AsyncSession,
    parent_artifact: Artifact,
    new_content: str,
    new_scenes: dict | None = None,
    new_metadata: dict | None = None,
) -> Artifact:
    import time

    new_id = f"{parent_artifact.id}_v{parent_artifact.version + 1}_{int(time.time())}"
    new_artifact = Artifact(
        id=new_id,
        session_id=parent_artifact.session_id,
        type=parent_artifact.type,
        content=new_content,
        scenes=json.dumps(new_scenes) if new_scenes else parent_artifact.scenes,
        meta_json=json.dumps(new_metadata) if new_metadata else parent_artifact.meta_json,
        version=parent_artifact.version + 1,
        parent_id=parent_artifact.id,
    )
    db.add(new_artifact)
    await db.commit()
    return new_artifact
