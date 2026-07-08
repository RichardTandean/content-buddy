import json
from openai import AsyncOpenAI
from app.config import settings
from app.services.checkpointer import get_thread_config
from app.services.profile_service import load_user_profile, apply_profile_delta

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

EVOLUTION_PROMPT = """A content creator just finished a working session with an AI assistant.
Extract what we learned about the creator's style and preferences.

Full session:
{full_session}

Current profile:
{current_profile}

Extract ONLY new information — things not already in the current profile.

Return as JSON delta (null if nothing new):
{{
  "vocabulary_updates": {{
    "add_preferred": [],
    "add_avoided": [],
    "add_signature": []
  }},
  "style_updates": {{
    "opening_pattern": null,
    "emotional_approach": null
  }},
  "new_principles": [],
  "hook_updates": {{
    "add_preferred": [],
    "add_avoided": []
  }},
  "feedback_entries": [
    {{
      "type": "approved",
      "what": "",
      "context": ""
    }}
  ]
}}"""


def _extract_session_text(final_state) -> str:
    if not final_state or not final_state.values:
        return ""

    state_values = final_state.values
    messages = state_values.get("messages", [])
    lines = []

    for m in messages:
        role = "User" if hasattr(m, "type") and hasattr(m, "content") else "AI"
        role = m.type if hasattr(m, "type") else role
        content = m.content if hasattr(m, "content") else str(m)
        lines.append(f"[{role}] {content[:500]}")

    pending = state_values.get("pending_reflections", [])
    if pending:
        lines.append(f"\n\nReflections captured during session: {json.dumps(pending, ensure_ascii=False)}")

    return "\n".join(lines)


def _profile_to_json(profile) -> str:
    if profile is None:
        return "{}"
    fields = {}
    for attr in ["vocabulary", "sentence_style", "transition_style", "deep_principles", "hook_patterns", "feedback_log"]:
        val = getattr(profile, attr, None)
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                pass
        fields[attr] = val
    return json.dumps(fields, ensure_ascii=False, indent=2)


async def evolve_profile_from_session(session_id: str, db):
    from app.graphs.companion_graph import get_compiled_graph

    graph = await get_compiled_graph()
    config = get_thread_config(session_id)

    try:
        final_state = await graph.aget_state(config)
    except Exception:
        return

    if not final_state or not final_state.values:
        return

    messages = final_state.values.get("messages", [])
    if len(messages) < 3:
        return

    session_text = _extract_session_text(final_state)
    current_profile = await load_user_profile(db)
    profile_json = _profile_to_json(current_profile)

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "user",
                "content": EVOLUTION_PROMPT.format(
                    full_session=session_text[:8000],
                    current_profile=profile_json,
                ),
            }],
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1] if "\n" in raw else raw
            raw = raw.rsplit("\n```", 1)[0] if "\n```" in raw else raw
        delta = json.loads(raw)
    except Exception:
        return

    if delta and any(
        delta.get(k)
        for k in ["vocabulary_updates", "style_updates", "new_principles", "hook_updates", "feedback_entries"]
    ):
        await apply_profile_delta(db, delta)
