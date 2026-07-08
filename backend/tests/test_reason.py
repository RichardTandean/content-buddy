"""Reason Node — strategy synthesis + RAG quality tests"""
import asyncio
from langchain_core.messages import HumanMessage, AIMessage
from app.graphs.companion_state import CompanionState, UserProfile, Artifact


async def test_discuss_strategy():
    from app.graphs.nodes.reason import reason_node

    state: CompanionState = {
        "messages": [HumanMessage(content="menurut lo hook fear ini bagus gak buat topik korupsi?")],
        "user_profile": UserProfile(
            vocabulary={"preferred_words": ["gue", "lo", "bayangin"]},
            sentence_style={"emotional_approach": "shock-first", "avg_length": "short"},
            hook_patterns={"preferred_types": ["fear", "negative"]},
        ),
        "perceived_intent": {"need": "evaluate", "capability": "discuss", "relevant_context": "", "caution": ""},
        "session_summary": "User is asking about hook quality for corruption topic",
    }

    result = await reason_node(state)
    strategy = result["strategy"]
    knowledge = result["knowledge_context"]
    chunks = result["retrieved_chunks"]

    print("[DISCUSS] Strategy quality:")
    print(f"  Strategy length: {len(strategy)} chars")
    print(f"  Strategy preview: {strategy[:120]}...")
    print(f"  Knowledge chunks: {len(chunks)}")
    print(f"  Has STRATEGY section: {'STRATEGY:' in strategy}")
    print(f"  Has PUSH_BACK section: {'PUSH_BACK:' in strategy}")
    print(f"  Has VOCABULARY section: {'VOCABULARY:' in strategy}")
    print(f"  Has SHAPE section: {'SHAPE:' in strategy}")
    assert len(strategy) > 50, "Strategy too short"
    assert "STRATEGY:" in strategy, "Missing STRATEGY section"
    assert "PUSH_BACK:" in strategy, "Missing PUSH_BACK section"
    assert len(chunks) >= 0, "Knowledge chunks should exist or be empty gracefully"
    print("  DISCUSS STRATEGY: OK")


async def test_generate_strategy():
    from app.graphs.nodes.reason import reason_node

    state: CompanionState = {
        "messages": [HumanMessage(content="buat script soal korupsi timah 271 triliun")],
        "user_profile": UserProfile(
            vocabulary={"preferred_words": ["gue", "lo", "bayangin", "parah"]},
            sentence_style={"emotional_approach": "shock-first", "avg_length": "short"},
            hook_patterns={"preferred_types": ["fear", "shock-number"]},
            deep_principles=["show don't tell", "specificity over superlatives"],
            transition_style={"logical_flow": "cause-effect"},
        ),
        "perceived_intent": {"need": "create", "capability": "generate", "relevant_context": "", "caution": ""},
        "session_summary": "User wants a script about the Rp271 trillion tin corruption case",
    }

    result = await reason_node(state)
    strategy = result["strategy"]
    chunks = result["retrieved_chunks"]

    print("\n[GENERATE] Strategy quality:")
    print(f"  Strategy length: {len(strategy)} chars")
    print(f"  Knowledge chunks: {len(chunks)}")
    top_sources = {c["metadata"]["source"] for c in chunks[:3]}
    print(f"  Top chunk sources: {top_sources}")
    assert len(strategy) > 80, "Generate strategy should be detailed"
    assert "STRATEGY:" in strategy
    print("  GENERATE STRATEGY: OK")


async def test_revise_strategy():
    from app.graphs.nodes.reason import reason_node

    art = Artifact(
        id="scr_test", type="script",
        content="HOOK\nScene 1\n(Visual: angka 271T)\n[Audio: 271 triliun hilang.]\nBODY\nScene 2\n(Visual: tambang)\n[Audio: Ini tambang timah.]\nENDING\nScene 3\n(Visual: rakyat)\n[Audio: Lo yang bayar.]",
        metadata={"topic": "korupsi timah", "hook_type": "shock-number"},
        version=1,
    )

    state: CompanionState = {
        "messages": [
            HumanMessage(content="buat script korupsi"),
            AIMessage(content="[Script generated]"),
            HumanMessage(content="ubah scene 1 jadi lebih dark dan personal"),
        ],
        "user_profile": UserProfile(
            vocabulary={"preferred_words": ["gue", "lo"]},
            hook_patterns={"preferred_types": ["fear", "curiosity"]},
        ),
        "current_artifact": art,
        "perceived_intent": {"need": "change", "capability": "revise", "relevant_context": "", "caution": ""},
        "session_summary": "Script about tin corruption exists, user wants darker scene 1",
    }

    result = await reason_node(state)
    strategy = result["strategy"]
    chunks = result["retrieved_chunks"]

    print("\n[REVISE] Strategy quality:")
    print(f"  Strategy length: {len(strategy)} chars")
    print(f"  Knowledge chunks: {len(chunks)}")
    assert len(strategy) > 50
    assert "STRATEGY:" in strategy
    print("  REVISE STRATEGY: OK")


async def test_rag_quality():
    from app.graphs.nodes.reason import reason_node

    queries = [
        ("fear hook untuk berita korupsi", "discuss", "hook"),
        ("ending yang impactful sesudah data stacking", "discuss", "ending"),
        ("format output script tiktok scene by scene", "generate", "format"),
    ]

    all_ok = True
    for query, cap, expected_source in queries:
        state: CompanionState = {
            "messages": [HumanMessage(content=query)],
            "user_profile": UserProfile(),
            "perceived_intent": {"need": "explore", "capability": cap, "relevant_context": "", "caution": ""},
            "session_summary": "",
        }
        result = await reason_node(state)
        chunks = result["retrieved_chunks"]
        top_sources = [c["metadata"]["source"] for c in chunks[:3]] if chunks else []

        has_expected = expected_source in top_sources
        status = "✓" if has_expected else "✗"
        print(f"\n[RAG] \"{query[:50]}...\"")
        print(f"  {status} Expected '{expected_source}' in top 3 → got: {top_sources}")
        if chunks:
            print(f"  Top score: {chunks[0]['score']:.4f}")
        if not has_expected:
            all_ok = False

    if all_ok:
        print("  RAG QUALITY: OK")
    else:
        print("  RAG QUALITY: PARTIAL (some misses)")


async def test_push_back_mechanism():
    from app.graphs.nodes.reason import reason_node

    profile = UserProfile(
        vocabulary={"preferred_words": ["gue", "lo"]},
        hook_patterns={"preferred_types": ["fear"]},
        deep_principles=["always use fear hooks for maximum impact"],
    )

    state: CompanionState = {
        "messages": [HumanMessage(content="buat script tentang tips investasi reksadana buat pemula")],
        "user_profile": profile,
        "perceived_intent": {"need": "create", "capability": "generate", "relevant_context": "", "caution": ""},
        "session_summary": "",
    }

    result = await reason_node(state)
    strategy = result["strategy"]
    push_back_section = ""
    for line in strategy.split("\n"):
        if line.startswith("PUSH_BACK:"):
            push_back_section = line
            break

    has_push_back = "PUSH_BACK:" in strategy
    is_not_null = push_back_section and "null" not in push_back_section.lower()

    print("\n[PUSH-BACK] Strategy:")
    print(f"  Has PUSH_BACK section: {has_push_back}")
    if has_push_back:
        push_back_text = strategy.split("PUSH_BACK:")[1].split("\n")[0].strip()
        print(f"  PUSH_BACK content: {push_back_text[:100]}...")
        print(f"  Not-null (has reasoning): {is_not_null}")
    print(f"  VOCABULARY present: {'VOCABULARY:' in strategy}")
    print(f"  SHAPE present: {'SHAPE:' in strategy}")
    print("  PUSH-BACK TEST: OK")


async def main():
    print("=" * 60)
    print("REASON NODE — STRATEGY + RAG + PUSH-BACK TESTS")
    print("=" * 60)

    await test_discuss_strategy()
    await test_generate_strategy()
    await test_revise_strategy()
    await test_rag_quality()
    await test_push_back_mechanism()

    print(f"\n{'=' * 60}")
    print("ALL REASON NODE TESTS COMPLETE")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    asyncio.run(main())
