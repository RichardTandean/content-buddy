"""
Debug Trace — Full LangGraph Agent Workflow

Shows every step: perceive → reason → act → reflect
With input/output at each node, including RAG chunks.

Usage:
  PYTHONPATH=. python tests/debug_trace.py "jelasin killer script"
  PYTHONPATH=. python tests/debug_trace.py "buat script korupsi timah"
  PYTHONPATH=. python tests/debug_trace.py "ubah scene 1 jadi lebih dark"
"""
import asyncio
import json
import sys
import time
from langchain_core.messages import HumanMessage

from app.graphs.companion_state import CompanionState, UserProfile, Artifact


def sep(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


async def trace(message: str, with_artifact: bool = False):
    from app.services.vector_store import initialize, _get_collection
    from app.graphs.nodes.perceive import perceive_node
    from app.graphs.nodes.reason import reason_node
    from app.graphs.nodes.act import act_node
    from app.graphs.nodes.reflect import reflect_node

    # Setup
    initialize()
    coll = _get_collection()
    print(f"[INIT] ChromaDB: {coll.count()} chunks ready\n")

    # Load profile
    from app.database import async_session
    from app.services.profile_service import load_user_profile
    async with async_session() as db:
        profile_row = await load_user_profile(db)

    profile = UserProfile()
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

    # State
    state: CompanionState = {
        "messages": [HumanMessage(content=message)],
        "user_profile": profile,
        "session_id": "debug_session",
    }

    if with_artifact:
        state["current_artifact"] = Artifact(
            id="scr_debug", type="script",
            content="HOOK\nScene 1\n(Visual: angka 271T)\n[Audio: 271 triliun hilang.]\nBODY\nScene 2\n",
            metadata={"topic": "korupsi", "hook_type": "shock-number"},
            version=1,
        )

    # ─── NODE 1: PERCEIVE ──────────────────────────
    sep("NODE 1: PERCEIVE — Classify user intent")
    t0 = time.time()
    p_result = await perceive_node(state)
    intent = p_result["perceived_intent"]
    state["perceived_intent"] = intent
    print(f"[PERCEIVE] Latency: {(time.time()-t0)*1000:.0f}ms")
    print(f"[PERCEIVE] Input:  \"{message[:100]}{'...' if len(message)>100 else ''}\"")
    print(f"[PERCEIVE] Output: need={intent.get('need')} | capability={intent.get('capability')}")
    print(f"[PERCEIVE] Caution: {intent.get('caution', '(none)')}")
    print(f"[PERCEIVE] Reasoning: {intent.get('reasoning', '(none)')}")

    # ─── NODE 2: REASON ────────────────────────────
    sep("NODE 2: REASON — Search knowledge + synthesize strategy")
    t0 = time.time()
    r_result = await reason_node(state)
    state["strategy"] = r_result["strategy"]
    state["knowledge_context"] = r_result["knowledge_context"]
    state["retrieved_chunks"] = r_result["retrieved_chunks"]
    print(f"[REASON] Latency: {(time.time()-t0)*1000:.0f}ms")

    print(f"\n[REASON] RAG — Search query:")
    from app.graphs.nodes.reason import _build_search_query
    print(f"  \"{_build_search_query(state)}\"")

    print(f"\n[REASON] RAG — Retrieved {len(state['retrieved_chunks'])} chunks:")
    for i, c in enumerate(state["retrieved_chunks"]):
        meta = c.get("metadata", {})
        score = c.get("score", 0)
        src = meta.get("source", "?")[:60]
        typ = meta.get("type", "?")
        page = meta.get("page", "?")
        preview = c["content"][:120].replace("\n", " ")
        print(f"  [{i+1}] [{typ}] {src} | page={page} | score={score:.3f}")
        print(f"      \"{preview}...\"")

    print(f"\n[REASON] Strategy (synthesized from knowledge):")
    for line in state["strategy"].split("\n")[:10]:
        print(f"  {line}")

    # ─── NODE 3: ACT ───────────────────────────────
    sep(f"NODE 3: ACT — Execute capability={intent.get('capability')}")
    t0 = time.time()
    a_result = await act_node(state)
    msgs = a_result.get("messages", [])
    artifact = a_result.get("current_artifact")
    print(f"[ACT] Latency: {(time.time()-t0)*1000:.0f}ms")

    if artifact:
        print(f"[ACT] Artifact created: id={artifact.id} | version={artifact.version}")
        scenes = artifact.scenes or {}
        print(f"[ACT] Scenes: {', '.join(f'{k}({len(v)})' for k,v in scenes.items() if v)}")
        print(f"[ACT] Script preview ({len(artifact.content)} chars):")
        print(f"  {artifact.content[:300].strip()}")

    if msgs:
        ai_msg = msgs[-1]
        print(f"\n[ACT] AI Response ({len(ai_msg.content if hasattr(ai_msg, 'content') else '')} chars):")
        print(f"{'─'*60}")
        print(ai_msg.content if hasattr(ai_msg, "content") else str(ai_msg))

    # ─── NODE 4: REFLECT ───────────────────────────
    sep("NODE 4: REFLECT — Extract learnings")
    t0 = time.time()
    state["messages"].extend(msgs)
    ref_result = await reflect_node(state)
    print(f"[REFLECT] Latency: {(time.time()-t0)*1000:.0f}ms")

    reflections = ref_result.get("pending_reflections", [])
    if reflections:
        for r in reflections:
            print(f"[REFLECT] Preference: [{r.get('category','?')}] {r.get('observation','')[:120]}")
    else:
        print(f"[REFLECT] No new preferences detected")
    if ref_result.get("session_summary"):
        print(f"[REFLECT] Session summary updated")

    # ─── SUMMARY ───────────────────────────────────
    sep("TRACE COMPLETE")
    print(f"Flow: PERCEIVE → REASON → ACT → REFLECT")
    print(f"Knowledge: {len(state['retrieved_chunks'])} chunks from ChromaDB ({coll.count()} total)")
    print(f"Profile: {len(profile.vocabulary.get('preferred_words', []))} preferred words loaded")
    print(f"Artifact: {'present (v' + str(artifact.version) + ')' if artifact else 'none'}")

    if artifact:
        print(f"\nArtifact detail:")
        print(f"  ID: {artifact.id}")
        print(f"  Type: {artifact.type}")
        print(f"  Content length: {len(artifact.content)} chars")


if __name__ == "__main__":
    msg = sys.argv[1] if len(sys.argv) > 1 else "jelasin killer script"
    has_artifact = "--artifact" in sys.argv
    asyncio.run(trace(msg, has_artifact))
