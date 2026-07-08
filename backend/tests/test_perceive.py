"""Perceive Node — 25 edge case tests"""
import asyncio
from langchain_core.messages import HumanMessage, AIMessage
from app.graphs.companion_state import CompanionState, UserProfile


TEST_CASES = [
    # ─── DISCUSS / EXPLORE ────────────────────────────────
    ("D01", "coba cari hook lain", "discuss", "explore", "brainstorm alternatives"),
    ("D02", "ada ide lain gak?", "discuss", "explore", "asking for more ideas"),
    ("D03", "gimana kalo pake angle yang lebih dark?", "discuss", "explore", "angle suggestion"),
    ("D04", "alternatif hook selain fear apa ya?", "discuss", "explore", "specific alternative"),
    ("D05", "opsi lain buat body?", "discuss", "explore", "body alternatives"),
    ("D06", "coba brainstorming dulu", "discuss", "explore", "explicit brainstorm"),

    # ─── DISCUSS / EVALUATE ───────────────────────────────
    ("D07", "menurut lo hook ini kuat gak?", "discuss", "evaluate", "asking opinion"),
    ("D08", "bagian ending-nya kurang nendang ya?", "discuss", "evaluate", "evaluating quality"),
    ("D09", "lo setuju gak sama approach gue ini?", "discuss", "evaluate", "seeking agreement"),
    ("D10", "ini udah cukup singkat belum?", "discuss", "evaluate", "length evaluation"),

    # ─── REVISE ───────────────────────────────────────────
    ("R01", "ubah scene 3 jadi lebih singkat", "revise", "change", "specific scene change"),
    ("R02", "hapus CTA-nya", "revise", "change", "remove element"),
    ("R03", "ganti hook jadi versi curiosity", "revise", "change", "replace hook"),
    ("R04", "rewrite bagian ending", "revise", "change", "rewrite section"),
    ("R05", "scene 2 kepanjangan, potong", "revise", "change", "trim scene"),
    ("R06", "edit visual di scene 5", "revise", "change", "edit specific scene"),

    # ─── GENERATE ─────────────────────────────────────────
    ("G01", "buat script soal korupsi sawit", "generate", "create", "new script request"),
    ("G02", "bikin konten tentang ETF bitcoin", "generate", "create", "new content request"),
    ("G03", "generate script baru dong", "generate", "create", "explicit generate"),
    ("G04", "https://cnbcindonesia.com/news/123", "generate", "create", "URL fast path"),

    # ─── AMBIGUOUS / EDGE ─────────────────────────────────
    ("E01", "lebih dark lagi bisa?", "revise", "change", "no explicit keyword — LLM sees modification"),
    ("E02", "hook-nya coba yang lebih nendang", "discuss", "explore", "'coba' → discuss, even with artifact"),
    ("E03", "gue mau diskusi dulu soal topik ini", "discuss", "explore", "explicit want discussion"),
    ("E04", "bisa tolong ubah tone-nya?", "revise", "change", "'ubah' keyword + artifact exists"),
    ("E05", "kalo gitu gimana?", "discuss", "explore", "ambiguous follow-up — explore is acceptable"),
]


async def test_perceive(require_artifact: bool = False):
    from app.graphs.nodes.perceive import perceive_node

    passed = 0
    failed = 0
    results = []

    for case_id, message, expected_cap, expected_need, description in TEST_CASES:
        if case_id.startswith("R") and not require_artifact:
            msg = f"[{case_id}] {description}: \"{message}\""
            results.append(f"  {msg}")
            results.append(f"    → SKIP (needs artifact)")
            continue

        state: CompanionState = {
            "messages": [HumanMessage(content=message)],
            "user_profile": UserProfile(),
        }

        if case_id.startswith("R") or require_artifact:
            from app.graphs.companion_state import Artifact
            state["current_artifact"] = Artifact(
                id="scr_test", type="script",
                content="HOOK\nScene 1\n(Visual: grafik)\n[Audio: test]\nBODY\nScene 2\n",
                metadata={"topic": "korupsi"},
            )
            if not state.get("messages"):
                state["messages"] = []

        result = await perceive_node(state)
        intent = result["perceived_intent"]
        cap = intent.get("capability", "")
        need = intent.get("need", "")

        caps_match = cap == expected_cap
        needs_match = need == expected_need
        ok = caps_match and needs_match

        status = "✓" if ok else "✗"
        detail = f"capability={cap} (want {expected_cap}), need={need} (want {expected_need})"
        if not ok:
            detail += f" | reasoning: {intent.get('reasoning', 'N/A')}"

        results.append(f"  {status} [{case_id}] {description}: \"{message}\"")
        results.append(f"    → {detail}")

        if ok:
            passed += 1
        else:
            failed += 1

    total = passed + failed
    results.append(f"\n  SUMMARY: {passed}/{total} passed, {failed} failed")
    return results, passed, failed


async def test_with_artifact():
    """Test REVISE cases that require an existing artifact."""
    from app.graphs.nodes.perceive import perceive_node
    from app.graphs.companion_state import Artifact

    art = Artifact(
        id="scr_test", type="script",
        content="HOOK\nScene 1\n(Visual: grafik)\n[Audio: test]\nBODY\nScene 2\n",
        metadata={"topic": "korupsi"},
    )

    revise_cases = [c for c in TEST_CASES if c[0].startswith("R")]
    results = []
    passed = 0
    failed = 0

    for case_id, message, expected_cap, expected_need, description in revise_cases:
        msgs = [
            HumanMessage(content="buat script korupsi"),
            AIMessage(content="[Script generated]"),
            HumanMessage(content=message),
        ]
        state: CompanionState = {
            "messages": msgs,
            "current_artifact": art,
            "user_profile": UserProfile(),
        }

        result = await perceive_node(state)
        intent = result["perceived_intent"]
        cap = intent.get("capability", "")
        need = intent.get("need", "")

        ok = cap == expected_cap and need == expected_need
        status = "✓" if ok else "✗"
        detail = f"capability={cap} (want {expected_cap}), need={need} (want {expected_need})"
        if not ok:
            detail += f" | reasoning: {intent.get('reasoning', 'N/A')}"

        results.append(f"  {status} [{case_id}] {description}: \"{message}\"")
        results.append(f"    → {detail} (WITH artifact context)")

        if ok:
            passed += 1
        else:
            failed += 1

    results.append(f"\n  REVISE SUMMARY: {passed}/{len(revise_cases)} passed, {failed} failed")
    return results, passed, failed


async def test_conversation_context():
    """Test that perceive uses conversation history, not just latest message."""
    from app.graphs.nodes.perceive import perceive_node
    from app.graphs.companion_state import Artifact

    results = []
    passed = 0
    failed = 0

    # Test: user rejects fear hook → still wants script, LLM routes to generate with caution
    msgs = [
        HumanMessage(content="buat script soal korupsi"),
        AIMessage(content="[Script with fear hook generated]"),
        HumanMessage(content="jangan pake fear hook deh, gue gak suka"),
    ]
    state: CompanionState = {
        "messages": msgs,
        "user_profile": UserProfile(),
    }
    result = await perceive_node(state)
    caution = result["perceived_intent"].get("caution", "")
    has_caution = len(caution) > 0
    ok = has_caution and result["perceived_intent"]["capability"] in ("discuss", "generate")
    status = "✓" if ok else "✗"
    results.append(f"  {status} [CTX1] Rejecting fear hook → {result['perceived_intent']['capability']} + caution: \"{caution[:80]}\"")
    if ok:
        passed += 1
    else:
        failed += 1

    # Test: ongoing discussion → should stay in discuss mode
    msgs2 = [
        HumanMessage(content="gimana hook yang bagus buat topik crypto?"),
        AIMessage(content="Ada beberapa opsi: curiosity hook atau fear hook..."),
        HumanMessage(content="curiosity sounds good, kasih contoh dong"),
    ]
    state2: CompanionState = {
        "messages": msgs2,
        "user_profile": UserProfile(),
    }
    result2 = await perceive_node(state2)
    ok2 = result2["perceived_intent"]["capability"] == "discuss"
    status2 = "✓" if ok2 else "✗"
    results.append(f"  {status2} [CTX2] Ongoing discussion follow-up → {result2['perceived_intent']['capability']}")
    if ok2:
        passed += 1
    else:
        failed += 1

    results.append(f"\n  CONTEXT SUMMARY: {passed}/{passed+failed} passed")
    return results, passed, failed


async def main():
    print("=" * 60)
    print("PERCEIVE NODE — 25 EDGE CASE TESTS")
    print("=" * 60)

    results1, p1, f1 = await test_perceive()
    print("\n".join(results1))

    print("\n" + "-" * 40)
    results2, p2, f2 = await test_with_artifact()
    print("\n".join(results2))

    print("\n" + "-" * 40)
    results3, p3, f3 = await test_conversation_context()
    print("\n".join(results3))

    total_passed = p1 + p2 + p3
    total_failed = f1 + f2 + f3
    total = total_passed + total_failed
    print(f"\n{'=' * 60}")
    print(f"FINAL: {total_passed}/{total} passed, {total_failed} failed")
    print(f"{'=' * 60}")

    if total_failed > 0:
        exit(1)

if __name__ == "__main__":
    asyncio.run(main())
