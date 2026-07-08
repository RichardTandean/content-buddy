"""Debug Trace API — Returns internal state from companion graph.

GET /api/debug/trace?message=jelasin+killer+script

Returns all intermediate state as JSON, including RAG chunks, strategy, etc.
"""
import json
import time
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.graphs.companion_state import UserProfile as CompanionProfile

logger = logging.getLogger("companion")

router = APIRouter(prefix="/api/debug", tags=["debug"])


class TraceRequest(BaseModel):
    message: str = Field(..., min_length=1)


@router.post("/trace")
async def debug_trace(body: TraceRequest):
    from app.graphs.nodes.perceive import perceive_node
    from app.graphs.nodes.reason import reason_node
    from app.graphs.nodes.act import act_node
    from app.graphs.companion_state import CompanionState
    from langchain_core.messages import HumanMessage
    from app.services.vector_store import initialize as init_vec, _get_collection

    init_vec()
    coll = _get_collection()

    profile = CompanionProfile()
    try:
        from app.database import async_session
        from app.services.profile_service import load_user_profile
        async with async_session() as db:
            profile_row = await load_user_profile(db)
        if profile_row:
            for f in ["vocabulary", "sentence_style", "transition_style",
                       "deep_principles", "hook_patterns", "feedback_log"]:
                val = getattr(profile_row, f, None)
                if isinstance(val, str):
                    try:
                        val = json.loads(val)
                    except Exception:
                        pass
                setattr(profile, f, val)
    except Exception:
        pass

    state: CompanionState = {
        "messages": [HumanMessage(content=body.message)],
        "user_profile": profile,
        "session_id": "debug_api",
    }

    trace = {"query": body.message, "chroma_chunks_total": coll.count()}

    # Node 1: Perceive
    t0 = time.time()
    p_result = await perceive_node(state)
    trace["perceive"] = {
        "latency_ms": round((time.time() - t0) * 1000),
        "intent": p_result["perceived_intent"],
    }
    state["perceived_intent"] = p_result["perceived_intent"]

    # Node 2: Reason
    t0 = time.time()
    r_result = await reason_node(state)
    trace["reason"] = {
        "latency_ms": round((time.time() - t0) * 1000),
        "chunks_retrieved": len(r_result.get("retrieved_chunks", [])),
        "chunks": [
            {
                "source": c["metadata"].get("source", "?")[:60],
                "type": c["metadata"].get("type", "?"),
                "page": c["metadata"].get("page", "?"),
                "score": c.get("score", 0),
                "preview": c["content"][:200],
            }
            for c in r_result.get("retrieved_chunks", [])
        ],
        "strategy": r_result.get("strategy", "")[:500],
    }
    state["strategy"] = r_result["strategy"]
    state["knowledge_context"] = r_result["knowledge_context"]
    state["retrieved_chunks"] = r_result["retrieved_chunks"]

    # Node 3: Act
    t0 = time.time()
    a_result = await act_node(state)
    msgs = a_result.get("messages", [])
    artifact = a_result.get("current_artifact")
    trace["act"] = {
        "latency_ms": round((time.time() - t0) * 1000),
        "capability": state["perceived_intent"].get("capability"),
        "has_artifact": artifact is not None,
        "artifact_id": artifact.id if artifact else None,
        "artifact_version": artifact.version if artifact else None,
        "script_length": len(artifact.content) if artifact else 0,
        "response": msgs[0].content[:500] if msgs and hasattr(msgs[0], "content") else "(no text)",
        "response_total_chars": len(msgs[0].content) if msgs and hasattr(msgs[0], "content") else 0,
    }

    return JSONResponse(trace)
