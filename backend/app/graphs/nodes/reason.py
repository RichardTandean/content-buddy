import json
import logging

from langchain_core.messages import HumanMessage
from openai import AsyncOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState
from app.services.vector_store import search as vector_search, initialize as init_vector_store

logger = logging.getLogger("companion.reason")

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

REASON_PROMPT = """You are a senior content strategist synthesizing an approach.

## What You Have
User's need: {perceived_intent}
User's style profile:
{user_profile}

Retrieved knowledge from knowledge base:
{knowledge_context}

Current script being worked on:
{current_artifact}

Session context: {session_summary}

## Your Job
Step 0 — RELEVANCE CHECK:
Look at the retrieved knowledge. Is it ACTUALLY relevant to what the user is asking?
- If the user is asking about content creation, TikTok scripts, hooks, retention, editing, personal branding → USE the knowledge
- If the user is having casual conversation, emotional venting, general life chat → IGNORE it. Respond naturally.
- If only SOME parts are relevant → use only the relevant parts. Don't force-fit everything.

Then synthesize ONE coherent strategy:

1. KNOWLEDGE SAYS (if relevant):
   Based on retrieved knowledge, what's the optimal approach here?

2. USER PROFILE SAYS:
   What's the user's default style for this type of request?

3. CONFLICT CHECK:
   Does knowledge-optimal conflict with user's default?
   → If YES: you SHOULD push back
   → If NO: align with user's style

4. PUSH BACK DECISION:
   If pushing back — what's the specific reasoning?
   Be concrete: "fear hook here will flatten escalation in scene 7-9 because..."
   Not generic: "fear hook might not work"

5. VOCABULARY GUIDE:
   For this specific response — what words are on-brand?
   What should be avoided?

6. RESPONSE SHAPE:
   For discuss: options? recommendation? question back to user?
   For generate: which hook type, what scene structure?
   For revise: what specifically to change, what to keep?

Output:
RELEVANCE: yes|no
STRATEGY: [1 paragraph — recommended approach, or 'casual conversation — no strategy needed']
PUSH_BACK: [null if no conflict, otherwise specific reasoning with concrete example]
VOCABULARY: [words to use | words to avoid]
SHAPE: [how to structure the response]"""


def _build_search_query(state: CompanionState) -> str:
    intent = state.get("perceived_intent", {})
    capability = intent.get("capability", "discuss")
    need = intent.get("need", "explore")

    messages = state.get("messages", [])
    latest_content = ""
    if messages:
        last = messages[-1]
        latest_content = last.content if hasattr(last, "content") else str(last)

    artifact = state.get("current_artifact")
    topic = ""
    if artifact and artifact.metadata:
        meta = artifact.metadata
        if isinstance(meta, dict):
            topic = meta.get("topic", "")
        elif isinstance(meta, str):
            try:
                topic = json.loads(meta).get("topic", "")
            except (json.JSONDecodeError, TypeError):
                pass

    parts = [capability]
    if topic:
        parts.append(topic)
    parts.append(latest_content[:200])

    return " ".join(parts)


def _format_chunks(chunks: list[dict]) -> str:
    if not chunks:
        return "(no relevant knowledge retrieved)"

    lines = []
    for c in chunks:
        source = c["metadata"].get("source", "unknown")
        score = c.get("score", 0)
        content = c["content"].strip()
        lines.append(f"--- [source: {source}, relevance: {score:.2f}] ---")
        lines.append(content)
    return "\n\n".join(lines)


def _format_artifact_for_reason(artifact) -> str:
    if artifact is None:
        return "(no script currently being worked on)"

    preview = artifact.content[:800] if artifact.content else "(empty)"
    meta = artifact.metadata
    topic = ""
    hook_type = ""
    if isinstance(meta, dict):
        topic = meta.get("topic", "")
        hook_type = meta.get("hook_type", "")
    elif isinstance(meta, str):
        try:
            m = json.loads(meta)
            topic = m.get("topic", "")
            hook_type = m.get("hook_type", "")
        except (json.JSONDecodeError, TypeError):
            pass

    return f"Topic: {topic}\nHook type: {hook_type}\nVersion: {artifact.version}\n\nScript:\n{preview}..."


def _format_profile_for_reason(profile) -> str:
    if profile is None:
        return "(no profile)"

    vocab = getattr(profile, "vocabulary", {})
    sentence = getattr(profile, "sentence_style", {})
    transition = getattr(profile, "transition_style", {})
    principles = getattr(profile, "deep_principles", [])
    hooks = getattr(profile, "hook_patterns", {})

    for field in [vocab, sentence, transition, hooks]:
        if isinstance(field, str):
            try:
                field = json.loads(field)
            except (json.JSONDecodeError, TypeError):
                pass

    if isinstance(principles, str):
        try:
            principles = json.loads(principles)
        except (json.JSONDecodeError, TypeError):
            pass

    lines = [
        f"Vocabulary: {json.dumps(vocab, ensure_ascii=False)}",
        f"Sentence style: {json.dumps(sentence, ensure_ascii=False)}",
        f"Transition style: {json.dumps(transition, ensure_ascii=False)}",
        f"Deep principles: {json.dumps(principles, ensure_ascii=False)}",
        f"Hook patterns: {json.dumps(hooks, ensure_ascii=False)}",
    ]
    return "\n".join(lines)


async def reason_node(state: CompanionState) -> dict:
    intent = state.get("perceived_intent", {})
    capability = intent.get("capability", "discuss")

    query = _build_search_query(state)
    logger.info(f"  RAG query: \"{query[:150]}\"")

    try:
        init_vector_store()
        chunks = await vector_search(query, top_k=8)
    except Exception:
        chunks = []

    if chunks and chunks[0].get("score", 0) < 0.48:
        logger.info(f"  RAG skipped — top score {chunks[0].get('score', 0):.3f} below threshold")
        chunks = []

    logger.info(f"  RAG chunks: {len(chunks)} retrieved")
    for i, c in enumerate(chunks[:5]):
        logger.info(f"    [{i+1}] {c['metadata'].get('source','?')[:50]} score={c.get('score',0):.3f}")

    knowledge_context = _format_chunks(chunks)

    formatted_prompt = REASON_PROMPT.format(
        perceived_intent=json.dumps(intent, ensure_ascii=False, indent=2),
        user_profile=_format_profile_for_reason(state.get("user_profile")),
        knowledge_context=knowledge_context,
        current_artifact=_format_artifact_for_reason(state.get("current_artifact")),
        session_summary=state.get("session_summary", "(new session)"),
    )

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": formatted_prompt}],
            temperature=0.2,
        )
        strategy_raw = response.choices[0].message.content.strip()
        logger.info(f"  Strategy: {len(strategy_raw)} chars")
    except Exception:
        strategy_raw = "STRATEGY: Respond naturally based on the user's request.\nPUSH_BACK: null\nVOCABULARY: \nSHAPE: direct response"
        logger.warning("  Strategy LLM failed, using fallback")

    return {
        "strategy": strategy_raw,
        "knowledge_context": knowledge_context,
        "retrieved_chunks": chunks,
    }
