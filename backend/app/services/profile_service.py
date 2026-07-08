import json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import UserProfile


async def load_user_profile(db: AsyncSession) -> UserProfile | None:
    result = await db.execute(
        select(UserProfile).where(UserProfile.id == "default")
    )
    return result.scalar_one_or_none()


async def save_user_profile(db: AsyncSession, profile_data: dict) -> UserProfile:
    result = await db.execute(
        select(UserProfile).where(UserProfile.id == "default")
    )
    profile = result.scalar_one_or_none()

    if profile:
        profile.vocabulary = json.dumps(profile_data.get("vocabulary", {}), ensure_ascii=False)
        profile.sentence_style = json.dumps(profile_data.get("sentence_style", {}), ensure_ascii=False)
        profile.transition_style = json.dumps(profile_data.get("transition_style", {}), ensure_ascii=False)
        profile.deep_principles = json.dumps(profile_data.get("deep_principles", []), ensure_ascii=False)
        profile.hook_patterns = json.dumps(profile_data.get("hook_patterns", {}), ensure_ascii=False)
        profile.feedback_log = json.dumps(profile_data.get("feedback_log", []), ensure_ascii=False)
    else:
        profile = UserProfile(
            id="default",
            vocabulary=json.dumps(profile_data.get("vocabulary", {}), ensure_ascii=False),
            sentence_style=json.dumps(profile_data.get("sentence_style", {}), ensure_ascii=False),
            transition_style=json.dumps(profile_data.get("transition_style", {}), ensure_ascii=False),
            deep_principles=json.dumps(profile_data.get("deep_principles", []), ensure_ascii=False),
            hook_patterns=json.dumps(profile_data.get("hook_patterns", {}), ensure_ascii=False),
            feedback_log=json.dumps(profile_data.get("feedback_log", []), ensure_ascii=False),
        )
        db.add(profile)

    await db.commit()
    return profile


async def apply_profile_delta(db: AsyncSession, delta: dict) -> UserProfile:
    profile = await load_user_profile(db)
    if not profile:
        profile = UserProfile(id="default")
        db.add(profile)

    current = {
        "vocabulary": json.loads(profile.vocabulary),
        "sentence_style": json.loads(profile.sentence_style),
        "transition_style": json.loads(profile.transition_style),
        "deep_principles": json.loads(profile.deep_principles),
        "hook_patterns": json.loads(profile.hook_patterns),
        "feedback_log": json.loads(profile.feedback_log),
    }

    vocab_updates = delta.get("vocabulary_updates", {})
    if vocab_updates:
        for key in ("add_preferred", "add_avoided", "add_signature"):
            field = key.replace("add_", "")
            current["vocabulary"].setdefault(f"{field}_words" if field != "signature" else "signature_phrases", [])
            for item in vocab_updates.get(key, []):
                target = current["vocabulary"].get(
                    f"{field}_words" if field != "signature" else "signature_phrases", []
                )
                if item not in target:
                    target.append(item)

    style_updates = delta.get("style_updates", {})
    for key, val in style_updates.items():
        if val is not None:
            current["sentence_style"][key] = val

    new_principles = delta.get("new_principles", [])
    for p in new_principles:
        if p not in current["deep_principles"]:
            current["deep_principles"].append(p)

    hook_updates = delta.get("hook_updates", {})
    for key in ("add_preferred", "add_avoided"):
        field = key.replace("add_", "")
        current["hook_patterns"].setdefault(f"{field}_types" if field != "preferred" else "preferred_types", [])
        for item in hook_updates.get(key, []):
            target = current["hook_patterns"].get(
                f"{field}_types" if field != "preferred" else "preferred_types", []
            )
            if item not in target:
                target.append(item)

    feedback = delta.get("feedback_entries", [])
    current["feedback_log"].extend(feedback)

    return await save_user_profile(db, current)


async def append_feedback_log(db: AsyncSession, entry: dict) -> None:
    profile = await load_user_profile(db)
    if not profile:
        profile = UserProfile(id="default")
        db.add(profile)

    log = json.loads(profile.feedback_log)
    log.append(entry)
    profile.feedback_log = json.dumps(log, ensure_ascii=False)
    await db.commit()


def _format_json_field(value, default=None) -> dict | list:
    if value is None:
        return default or {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return default or {}
    return default or {}


def format_profile_full(profile: UserProfile | None) -> str:
    if not profile:
        return ""

    vocab = _format_json_field(profile.vocabulary)
    sentence = _format_json_field(profile.sentence_style)
    transition = _format_json_field(profile.transition_style)
    principles = _format_json_field(profile.deep_principles, [])
    hooks = _format_json_field(profile.hook_patterns)

    lines = [
        "## User Style Profile",
        f"**Vocabulary:**",
        f"- Preferred words: {', '.join(vocab.get('preferred_words', []))}",
        f"- Avoid: {', '.join(vocab.get('avoided_words', []))}",
        f"- Signature phrases: {', '.join(vocab.get('signature_phrases', []))}",
        f"- Number style: {vocab.get('number_style', '')}",
        "",
        f"**Writing Style:**",
        f"- Sentence length: {sentence.get('avg_length', '')}",
        f"- Structure: {sentence.get('structure', '')}",
        f"- Emotional approach: {sentence.get('emotional_approach', '')}",
        f"- Opening pattern: {sentence.get('opening_pattern', '')}",
        "",
        f"**Transitions:**",
        f"- Flow type: {transition.get('logical_flow', '')}",
        f"- Between scenes: {transition.get('between_scenes', '')}",
        f"- Phrases: {', '.join(transition.get('transition_phrases', []))}",
        "",
        f"**Core Principles:**",
    ]
    for p in principles:
        lines.append(f"- {p}")

    lines.extend([
        "",
        f"**Hook Preferences:**",
        f"- Preferred types: {', '.join(hooks.get('preferred_types', []))}",
        f"- Opening formula: {hooks.get('opening_formula', '')}",
        f"- Avoid: {', '.join(hooks.get('avoided_approaches', []))}",
    ])

    return "\n".join(lines)


def format_profile_brief(profile: UserProfile | None) -> str:
    if not profile:
        return "No profile available."

    vocab = _format_json_field(profile.vocabulary)
    sentence = _format_json_field(profile.sentence_style)
    transition = _format_json_field(profile.transition_style)
    principles = _format_json_field(profile.deep_principles, [])
    hooks = _format_json_field(profile.hook_patterns)

    return (
        f"Style: {sentence.get('emotional_approach', '')}, "
        f"{sentence.get('avg_length', '')} sentences. "
        f"Prefers: {', '.join(vocab.get('preferred_words', [])[:5])}. "
        f"Hooks: {', '.join(hooks.get('preferred_types', [])[:3])}. "
        f"Principles: {'; '.join(principles[:3])}."
    )
