"""Phase 12 — End-to-End Test Suite for ContentScript AI v2

Validates the full Stateful Companion Architecture against the
checklist from contentscript-ai-v2-stateful-companion.md

Run: PYTHONPATH=. python tests/test_e2e.py
"""
import asyncio
import json
import sys
from httpx import ASGITransport, AsyncClient


PASSED: list[str] = []
FAILED: list[tuple[str, str]] = []


def report(name: str, ok: bool, detail: str = ""):
    marker = "✓" if ok else "✗"
    line = f"  {marker} {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    if ok:
        PASSED.append(name)
    else:
        FAILED.append((name, detail))


async def _stream_chat(client: AsyncClient, session_id: str, content: str, timeout: float = 180.0) -> dict:
    events = {"types": [], "tokens": [], "statuses": [], "done": None}
    async with client.stream(
        "POST",
        f"/api/sessions/{session_id}/chat",
        json={"content": content},
        timeout=timeout,
    ) as response:
        if response.status_code != 200:
            return {**events, "status_code": response.status_code}
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                try:
                    data = json.loads(line.replace("data: ", "").strip())
                    events["types"].append(data.get("type"))
                    if data.get("type") == "token":
                        events["tokens"].append(data.get("content", ""))
                    elif data.get("type") == "status":
                        events["statuses"].append(data.get("status"))
                    elif data.get("type") == "done":
                        events["done"] = data
                except json.JSONDecodeError:
                    pass
    events["status_code"] = 200
    events["full_response"] = "".join(events["tokens"])
    return events


async def test_perceive_routing():
    """Phase 1 checklist — perceive routes correctly"""
    print("\n[Phase 1] Perceive routing...")
    from langchain_core.messages import HumanMessage, AIMessage
    from app.graphs.nodes.perceive import perceive_node
    from app.graphs.companion_state import UserProfile, Artifact

    cases = [
        ("coba cari hook lain", "discuss", None),
        ("ada ide lain gak?", "discuss", None),
        ("buat script korupsi sawit", "generate", None),
        ("https://cnbc.com/news/123", "generate", None),
    ]
    for msg, expected, _ in cases:
        result = await perceive_node({
            "messages": [HumanMessage(content=msg)],
            "user_profile": UserProfile(),
        })
        cap = result["perceived_intent"].get("capability")
        report(f"perceive: \"{msg[:40]}\" → {cap}", cap == expected, f"want {expected}")

    art = Artifact(id="scr_t", type="script", content="HOOK\nScene 1\n", metadata={"topic": "x"})
    revise_cases = [
        ("ubah scene 3", "revise"),
        ("hapus CTA", "revise"),
        ("rewrite ending", "revise"),
    ]
    for msg, expected in revise_cases:
        result = await perceive_node({
            "messages": [
                HumanMessage(content="buat script"),
                AIMessage(content="[Script generated]"),
                HumanMessage(content=msg),
            ],
            "current_artifact": art,
            "user_profile": UserProfile(),
        })
        cap = result["perceived_intent"].get("capability")
        report(f"perceive (with artifact): \"{msg}\" → {cap}", cap == expected, f"want {expected}")


async def test_rag_search():
    """Phase 3 RAG checklist — vector search returns relevant chunks"""
    print("\n[Phase 3] RAG search quality...")
    from app.services.vector_store import search, initialize, _get_collection

    initialize()
    coll = _get_collection()
    report("ChromaDB collection populated", coll.count() >= 16, f"count={coll.count()}")

    queries = [
        ("fear hook untuk topik korupsi", "hook"),
        ("ending CTA yang bagus", "ending"),
        ("format output script", "format"),
    ]
    for query, expected in queries:
        chunks = await search(query, top_k=3)
        sources = [c["metadata"].get("source") for c in chunks]
        report(f"RAG: \"{query[:40]}\" → top sources: {sources}", expected in sources)


async def test_reason_synthesis():
    """Phase 3 Reason checklist — strategy + push-back"""
    print("\n[Phase 3] Reason synthesis...")
    from langchain_core.messages import HumanMessage
    from app.graphs.nodes.reason import reason_node
    from app.graphs.companion_state import UserProfile

    state = {
        "messages": [HumanMessage(content="buat script soal korupsi triliun")],
        "user_profile": UserProfile(
            vocabulary={"preferred_words": ["gue", "lo", "bayangin"]},
            hook_patterns={"preferred_types": ["fear"]},
            deep_principles=["always shock-first"],
        ),
        "perceived_intent": {"need": "create", "capability": "generate", "relevant_context": "", "caution": ""},
        "session_summary": "",
    }
    result = await reason_node(state)
    strategy = result.get("strategy", "")

    report("Strategy generated", len(strategy) > 80, f"length={len(strategy)}")
    report("STRATEGY section present", "STRATEGY:" in strategy)
    report("PUSH_BACK section present", "PUSH_BACK:" in strategy)
    report("VOCABULARY section present", "VOCABULARY:" in strategy)
    report("Strategy uses RAG knowledge", len(result.get("retrieved_chunks", [])) > 0,
           f"chunks={len(result.get('retrieved_chunks', []))}")


async def test_chat_e2e_discuss(client: AsyncClient):
    """Phase 4 — Discussion flow E2E with profile injection"""
    print("\n[Phase 4] Discuss E2E with profile...")
    r = await client.post("/api/sessions", json={"title": "E2E discuss"})
    sid = r.json()["id"]

    events = await _stream_chat(client, sid, "menurut lo hook fear bagus gak?")

    report("Chat returns 200", events.get("status_code") == 200)
    report("Status events streamed", set(events["statuses"]) >= {"understanding", "thinking", "responding"},
           f"got {events['statuses']}")
    report("Tokens streamed", len(events["tokens"]) > 10, f"count={len(events['tokens'])}")
    report("Done event present", events.get("done") is not None)

    full = events.get("full_response", "")
    persona_words = sum(1 for w in ["gue", "lo"] if w in full.lower())
    report("AI uses 'gue/lo' (profile vocab)", persona_words >= 2, f"matches={persona_words}")

    r = await client.get(f"/api/sessions/{sid}")
    msgs = r.json()["messages"]
    report("User + assistant message saved", len(msgs) == 2, f"count={len(msgs)}")


async def test_chat_e2e_generate(client: AsyncClient):
    """Phase 1 + 3 — Generate flow saves artifact, not raw script in messages.content"""
    print("\n[Phase 1+3] Generate E2E with artifact storage...")
    r = await client.post("/api/sessions", json={"title": "E2E generate"})
    sid = r.json()["id"]

    events = await _stream_chat(
        client, sid, "buat script soal tips investasi pemula yang hemat", timeout=300.0
    )

    report("Generate returns 200", events.get("status_code") == 200)
    done = events.get("done") or {}
    artifact_id = done.get("artifact_id")
    report("Artifact ID returned", bool(artifact_id) and artifact_id.startswith("scr_"),
           f"id={artifact_id}")
    report("Script content non-empty", len(done.get("script", "")) > 200,
           f"length={len(done.get('script', ''))}")

    from app.database import async_session
    from app.services.artifact_store import get_artifact_by_id
    if artifact_id:
        async with async_session() as db:
            artifact = await get_artifact_by_id(db, artifact_id)
            report("Artifact persisted in DB", artifact is not None)
            if artifact:
                report("Artifact has scenes JSON", artifact.scenes is not None)
                report("Artifact has metadata JSON", artifact.meta_json is not None)

    r = await client.get(f"/api/sessions/{sid}")
    msgs = r.json()["messages"]
    asst_msg = next((m for m in msgs if m["role"] == "assistant"), None)
    report("Assistant message saved", asst_msg is not None)


async def test_chat_e2e_state_persists(client: AsyncClient):
    """Checkpointer state persists within a session"""
    print("\n[Phase 4] State persistence within session...")
    r = await client.post("/api/sessions", json={"title": "State persist"})
    sid = r.json()["id"]

    e1 = await _stream_chat(client, sid, "halo, gue mau ngobrol soal hook")
    e2 = await _stream_chat(client, sid, "tadi gue tanya apa?")

    report("Two-turn conversation completes", e1.get("status_code") == 200 and e2.get("status_code") == 200)

    r = await client.get(f"/api/sessions/{sid}")
    msgs = r.json()["messages"]
    report("All 4 messages saved (2 user + 2 assistant)", len(msgs) == 4, f"count={len(msgs)}")


async def test_session_end_endpoint(client: AsyncClient):
    """Phase 8 — POST /sessions/{id}/end triggers profile evolution"""
    print("\n[Phase 8] Session end endpoint...")
    r = await client.post("/api/sessions", json={"title": "End test"})
    sid = r.json()["id"]

    await _stream_chat(client, sid, "gimana cara bikin hook yang lebih curiosity ya?")

    r = await client.post(f"/api/sessions/{sid}/end")
    report("End session endpoint returns 200", r.status_code == 200, f"got {r.status_code}")
    if r.status_code == 200:
        report("End response has session_id", "session_id" in r.json())


async def test_profile_loaded():
    """Phase 11 — Profile bootstrapped and loaded"""
    print("\n[Phase 11] Profile DB state...")
    from app.database import async_session
    from app.services.profile_service import load_user_profile

    async with async_session() as db:
        profile = await load_user_profile(db)
        report("User profile exists in DB", profile is not None)
        if profile:
            vocab = json.loads(profile.vocabulary) if isinstance(profile.vocabulary, str) else profile.vocabulary
            report("Profile has preferred_words", len(vocab.get("preferred_words", [])) > 0,
                   f"count={len(vocab.get('preferred_words', []))}")


async def test_404_unknown_session(client: AsyncClient):
    """Regression — unknown session returns 404, not 500"""
    print("\n[Regression] Edge cases...")
    r = await client.get("/api/sessions/nonexistent-id-xyz")
    report("Unknown session GET returns 404", r.status_code == 404)

    r = await client.post(
        "/api/sessions/nonexistent-id-xyz/chat",
        json={"content": "halo bro testing 123"},
    )
    report("Unknown session chat returns 404", r.status_code == 404, f"got {r.status_code}")


async def main():
    print("=" * 70)
    print("PHASE 12 — END-TO-END TEST SUITE")
    print("=" * 70)

    from app.main import app
    transport = ASGITransport(app=app)

    await test_perceive_routing()
    await test_rag_search()
    await test_reason_synthesis()
    await test_profile_loaded()

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await test_404_unknown_session(client)
        await test_chat_e2e_discuss(client)
        await test_chat_e2e_state_persists(client)
        await test_session_end_endpoint(client)
        await test_chat_e2e_generate(client)

    print("\n" + "=" * 70)
    total = len(PASSED) + len(FAILED)
    print(f"RESULTS: {len(PASSED)}/{total} passed, {len(FAILED)} failed")
    print("=" * 70)

    if FAILED:
        print("\nFAILED TESTS:")
        for name, detail in FAILED:
            print(f"  ✗ {name} — {detail}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
