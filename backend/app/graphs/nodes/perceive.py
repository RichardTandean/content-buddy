import json
import logging
from langchain_core.messages import HumanMessage, AIMessage
from openai import AsyncOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState

logger = logging.getLogger("companion.perceive")

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

PERCEIVE_PROMPT = """You are analyzing what a content creator needs right now.

## Full Context
Conversation so far:
{messages}

Current script being worked on:
{current_artifact}

User's style profile:
{user_profile}

User's latest message:
"{latest_message}"

## Your Job
Understand what the user ACTUALLY needs — not just what they literally said. Pay close attention to whether they are ASKING FOR AN EXPLANATION vs ASKING YOU TO CREATE something.

Determine:

1. NEED TYPE (pick one):
   - explore     : user wants to brainstorm, think through options, get ideas
   - evaluate    : user wants your opinion on something specific
   - create      : user wants a new script generated
   - change      : user wants something specific modified in existing script

2. CAPABILITY NEEDED:
   - discuss     : explore + evaluate
   - generate    : create (only when user explicitly wants new script from scratch)
   - revise      : change (only when there's an existing script AND user points to specific change)

3. RELEVANT CONTEXT:
   What from the conversation history is most relevant to this message?

4. CAUTION:
   Anything the agent should be careful about in this response?

## Critical Rules

IMPORTANT — Words that indicate DISCUSSION, not generation:
"jelasin", "jelaskan", "apa itu", "gimana cara", "maksudnya", "definisi", "arti", "contoh", "kapan", "kenapa", "tolong jelasin"
→ These words mean the user wants an EXPLANATION, not a script. Classify as explore/evaluate → discuss EVEN IF the word "script" or "hook" is in the message.

"cari", "coba", "ada ide", "menurut lo", "gimana kalo", "alternatif", "opsi lain"
→ ALWAYS explore → ALWAYS discuss

"ubah", "hapus", "ganti", "rewrite", "potong", "edit" + existing script exists
→ change → revise

"buat", "bikin", "generate", "tulis", "bikinin"
→ classify as create → generate ONLY when:
  1. User provides a URL, OR
  2. User provides a SPECIFIC topic (e.g., "buat script soal korupsi timah 271 triliun")
→ If user just says "buatin script" with NO topic, link, or detail → classify as explore → discuss
   The agent should ask clarifying questions first: what topic? what angle? any article?

Return as JSON:
{{
  "need": "explore|evaluate|create|change",
  "capability": "discuss|generate|revise",
  "relevant_context": "",
  "caution": "",
  "reasoning": ""
}}"""


def _format_messages(messages: list) -> str:
    if not messages:
        return "(no previous conversation)"
    lines = []
    for m in messages[-20:]:
        role = "User" if isinstance(m, HumanMessage) else "Assistant"
        content = m.content[:300] if m.content else "(empty)"
        lines.append(f"[{role}] {content}")
    return "\n".join(lines)


def _format_artifact(artifact) -> str:
    if artifact is None:
        return "(no script currently being worked on)"
    preview = artifact.content[:500] if artifact.content else "(empty)"
    meta = getattr(artifact, "metadata", None)
    topic = ""
    if meta:
        if isinstance(meta, dict):
            topic = meta.get("topic", "")
        elif isinstance(meta, str):
            try:
                topic = json.loads(meta).get("topic", "")
            except (json.JSONDecodeError, TypeError):
                pass
    return f"Topic: {topic}\nScript preview: {preview}..."


def _format_profile_brief(profile) -> str:
    if profile is None:
        return "No profile available."
    vocab = getattr(profile, "vocabulary", {})
    sentence = getattr(profile, "sentence_style", {})
    hooks = getattr(profile, "hook_patterns", {})
    if isinstance(vocab, str):
        try:
            vocab = json.loads(vocab)
        except (json.JSONDecodeError, TypeError):
            vocab = {}
    if isinstance(sentence, str):
        try:
            sentence = json.loads(sentence)
        except (json.JSONDecodeError, TypeError):
            sentence = {}
    if isinstance(hooks, str):
        try:
            hooks = json.loads(hooks)
        except (json.JSONDecodeError, TypeError):
            hooks = {}

    return (
        f"Style: {sentence.get('emotional_approach', '')}, "
        f"{sentence.get('avg_length', '')} sentences. "
        f"Hooks: {', '.join(hooks.get('preferred_types', [])[:3])}."
    )


async def perceive_node(state: CompanionState) -> dict:
    messages = state.get("messages", [])
    if not messages:
        return {"perceived_intent": {"need": "explore", "capability": "discuss", "relevant_context": "", "caution": "", "reasoning": "no messages"}}

    latest = messages[-1]
    latest_content = latest.content if hasattr(latest, "content") else str(latest)

    logger.info(f"[PERCEIVE] Input: \"{latest_content[:100]}\"")

    if isinstance(latest_content, str) and (latest_content.startswith("http://") or latest_content.startswith("https://")):
        logger.info("[PERCEIVE] URL detected → auto generate")
        return {
            "perceived_intent": {
                "need": "create",
                "capability": "generate",
                "relevant_context": "URL provided for article crawling",
                "caution": "",
                "reasoning": "URL detected — auto-generate",
            }
        }

    history = messages[:-1] if len(messages) > 1 else []
    current_artifact = state.get("current_artifact")
    user_profile = state.get("user_profile")

    formatted_prompt = PERCEIVE_PROMPT.format(
        messages=_format_messages(history),
        current_artifact=_format_artifact(current_artifact),
        user_profile=_format_profile_brief(user_profile),
        latest_message=latest_content,
    )

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": formatted_prompt}],
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1] if "\n" in raw else raw
            raw = raw.rsplit("\n```", 1)[0] if "\n```" in raw else raw
            raw = raw.strip()
        perceived = json.loads(raw)
    except (json.JSONDecodeError, Exception):
        perceived = {"need": "explore", "capability": "discuss", "relevant_context": "", "caution": "", "reasoning": "fallback — parse error"}

    logger.info(f"[PERCEIVE] → need={perceived.get('need')} capability={perceived.get('capability')} | {perceived.get('reasoning', '')[:100]}")
    if perceived.get('caution'):
        logger.info(f"[PERCEIVE] ⚠ caution: {perceived['caution'][:120]}")

    return {"perceived_intent": perceived}
