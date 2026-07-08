import json
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.profile_service import load_user_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _parse(value, default):
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return default
    return default


@router.get("")
async def get_profile(db: AsyncSession = Depends(get_db)):
    profile = await load_user_profile(db)
    if not profile:
        return None

    return {
        "id": profile.id,
        "vocabulary": _parse(profile.vocabulary, {}),
        "sentence_style": _parse(profile.sentence_style, {}),
        "transition_style": _parse(profile.transition_style, {}),
        "deep_principles": _parse(profile.deep_principles, []),
        "hook_patterns": _parse(profile.hook_patterns, {}),
        "feedback_log": _parse(profile.feedback_log, []),
        "last_updated": profile.last_updated.isoformat() if profile.last_updated else None,
    }
