import json
import logging

from langchain_core.messages import HumanMessage, AIMessage
from openai import AsyncOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState

logger = logging.getLogger("companion.reflect")

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

REFLECT_PROMPT = """Analyze what just happened in this exchange and extract learnings.

User's message: {user_message}
Agent's response: {agent_response}
Strategy used: {strategy}
Capability used: {capability}
Current artifact state: {artifact}

Extract:
1. Did user seem satisfied? (based on their message tone/content)
2. Any implicit preference revealed? (e.g., user's phrasing reveals preference)
3. Any pattern worth noting for future sessions?

Return as JSON (null if nothing notable):
{{
  "satisfaction_signal": "positive|neutral|negative",
  "preference_revealed": null | {{
    "category": "vocabulary|style|hook|transition|structure",
    "observation": "",
    "example": ""
  }},
  "session_note": null | ""
}}"""

SUMMARY_PROMPT = """Summarize this conversation segment in 2-3 sentences.
Focus on: what was discussed, what decisions were made, what the user's current goal is.

Conversation:
{messages}

Previous summary: {previous_summary}

New summary (2-3 sentences):"""


def _format_artifact_brief(artifact) -> str:
    if artifact is None:
        return "(no script)"
    topic = ""
    meta = artifact.metadata if hasattr(artifact, "metadata") else None
    if isinstance(meta, dict):
        topic = meta.get("topic", "")
    elif isinstance(meta, str):
        try:
            topic = json.loads(meta).get("topic", "")
        except (json.JSONDecodeError, TypeError):
            pass
    return f"script about '{topic}' (v{artifact.version})" if topic else f"script (v{artifact.version})"


async def reflect_node(state: CompanionState) -> dict:
    messages = state.get("messages", [])
    if len(messages) < 2:
        return {}

    user_msgs = [m for m in messages if isinstance(m, HumanMessage)]
    ai_msgs = [m for m in messages if isinstance(m, AIMessage)]
    if not user_msgs or not ai_msgs:
        return {}

    capability = state.get("perceived_intent", {}).get("capability", "discuss")

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "user",
                "content": REFLECT_PROMPT.format(
                    user_message=user_msgs[-1].content,
                    agent_response=ai_msgs[-1].content[:500] if ai_msgs[-1].content else "(empty)",
                    strategy=state.get("strategy", "")[:300],
                    capability=capability,
                    artifact=_format_artifact_brief(state.get("current_artifact")),
                ),
            }],
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1] if "\n" in raw else raw
            raw = raw.rsplit("\n```", 1)[0] if "\n```" in raw else raw
        reflection = json.loads(raw)
    except Exception:
        reflection = {"satisfaction_signal": "neutral", "preference_revealed": None, "session_note": None}

    pending = list(state.get("pending_reflections", []) or [])
    if reflection.get("preference_revealed"):
        pending.append(reflection["preference_revealed"])
        logger.info(f"[REFLECT] Preference: [{reflection['preference_revealed'].get('category','?')}] {reflection['preference_revealed'].get('observation','')[:120]}")

    result = {"pending_reflections": pending}

    if len(messages) % 5 == 0 and len(messages) >= 5:
        try:
            recent = messages[-10:]
            conv_text = "\n".join(
                f"[{'User' if isinstance(m, HumanMessage) else 'AI'}] {m.content[:200]}"
                for m in recent if hasattr(m, "content")
            )
            summary_response = await client.chat.completions.create(
                model="deepseek-chat",
                messages=[{
                    "role": "user",
                    "content": SUMMARY_PROMPT.format(
                        messages=conv_text,
                        previous_summary=state.get("session_summary", "(new session)"),
                    ),
                }],
                temperature=0.2,
            )
            result["session_summary"] = summary_response.choices[0].message.content.strip()
        except Exception:
            pass

    return result
