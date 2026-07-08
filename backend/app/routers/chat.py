import json
import re
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from langchain_core.messages import HumanMessage, AIMessage

from app.database import get_db
from app.models import Session, Message
from app.schemas import ChatRequest
from app.services.checkpointer import get_thread_config
from app.services.profile_service import load_user_profile
from app.graphs.companion_state import UserProfile as CompanionUserProfile

router = APIRouter(prefix="/api/sessions", tags=["chat"])


@router.post("/{session_id}/chat")
async def chat(session_id: str, body: ChatRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Session)
        .where(Session.id == session_id)
        .options(selectinload(Session.messages))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session tidak ditemukan")

    user_msg = Message(session_id=session_id, role="user", content=body.content)
    db.add(user_msg)

    if not session.title or session.title == "New Session":
        session.title = body.content[:80] + ("..." if len(body.content) > 80 else "")
    await db.commit()

    profile = await load_user_profile(db)
    companion_profile = CompanionUserProfile()
    if profile:
        for field in ["vocabulary", "sentence_style", "transition_style",
                       "deep_principles", "hook_patterns", "feedback_log"]:
            val = getattr(profile, field, None)
            if isinstance(val, str):
                try:
                    val = json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    pass
            setattr(companion_profile, field, val)

    from app.services.artifact_store import get_latest_artifact
    from app.graphs.companion_state import Artifact as CompanionArtifact
    latest_db = await get_latest_artifact(db, session_id)
    current_artifact = None
    if latest_db:
        meta = json.loads(latest_db.meta_json) if latest_db.meta_json else {}
        scenes = json.loads(latest_db.scenes) if latest_db.scenes else None
        current_artifact = CompanionArtifact(
            id=latest_db.id,
            type=latest_db.type,
            content=latest_db.content,
            scenes=scenes,
            metadata=meta,
            version=latest_db.version,
            parent_id=latest_db.parent_id,
            created_at=latest_db.created_at.isoformat() if latest_db.created_at else "",
        )

    from app.graphs.companion_graph import get_compiled_graph
    graph = await get_compiled_graph()

    input_state = {
        "messages": [HumanMessage(content=body.content)],
        "user_profile": companion_profile,
        "session_id": session_id,
        "current_artifact": current_artifact,
    }
    config = get_thread_config(session_id)

    async def event_stream():
        accumulated = ""
        artifact_id = None
        saved = False
        last_ai_message = ""

        try:
            async for event in graph.astream_events(input_state, config, version="v2"):
                kind = event.get("event", "")

                if kind == "on_chain_start":
                    name = event.get("name", "")
                    if name == "perceive":
                        yield _sse("status", "understanding")
                    elif name == "reason":
                        yield _sse("status", "thinking")
                    elif name == "act":
                        accumulated = ""
                        yield _sse("status", "responding")

                elif kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk", None)
                    if chunk and chunk.content:
                        accumulated += chunk.content
                        yield _sse("token", chunk.content)

                elif kind == "on_chain_end":
                    name = event.get("name", "")
                    if name == "act":
                        output = event.get("data", {}).get("output", {})
                        current_artifact = output.get("current_artifact")

                        if current_artifact:
                            artifact_id = current_artifact.id if hasattr(current_artifact, "id") else None

                        msgs = output.get("messages", [])
                        for m in msgs:
                            if isinstance(m, AIMessage) and m.content:
                                last_ai_message = m.content

                        final_content = last_ai_message or accumulated

                        if not saved and final_content.strip():
                            saved = True
                            clean = strip_markdown(final_content)
                            msg = Message(
                                session_id=session_id,
                                role="assistant",
                                content=clean,
                                artifact_id=artifact_id,
                            )
                            db.add(msg)
                            await db.commit()

                        yield _sse("done", None, {
                            "script": strip_markdown(final_content) if artifact_id else "",
                            "response": strip_markdown(final_content) if not artifact_id else "",
                            "artifact_id": artifact_id,
                        })

            if not saved and accumulated.strip():
                final = last_ai_message or accumulated
                clean = strip_markdown(final)
                msg = Message(
                    session_id=session_id,
                    role="assistant",
                    content=clean,
                    artifact_id=artifact_id,
                )
                db.add(msg)
                await db.commit()

        except Exception as e:
            yield _sse("error", str(e))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event_type: str, message: str | None = None, extra: dict | None = None) -> str:
    payload: dict = {"type": event_type}
    if event_type == "status":
        payload["status"] = message or ""
    elif event_type == "error":
        payload["message"] = message or ""
    elif event_type == "token":
        payload["content"] = message or ""
    if extra:
        payload.update(extra)
    return f"data: {json.dumps(payload)}\n\n"


def strip_markdown(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"_(.+?)_", r"\1", text)
    text = re.sub(r"#{1,6}\s+", "", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"-{3,}", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
