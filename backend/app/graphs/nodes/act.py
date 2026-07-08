import logging
from langchain_core.messages import AIMessage

from app.graphs.companion_state import CompanionState

logger = logging.getLogger("companion.act")


async def act_node(state: CompanionState) -> dict:
    intent = state.get("perceived_intent", {})
    capability = intent.get("capability", "discuss")

    logger.info(f"[ACT] capability={capability}")

    if capability == "discuss":
        return await _discuss(state)
    elif capability == "generate":
        return await _generate(state)
    elif capability == "revise":
        return await _revise(state)
    else:
        return {
            "messages": [AIMessage(content="Maaf, gue nggak ngerti maksud lo. Coba jelasin lagi.")]
        }


async def _discuss(state: CompanionState) -> dict:
    from app.graphs.capabilities.discuss import run_discuss
    return await run_discuss(state)


async def _generate(state: CompanionState) -> dict:
    from app.graphs.capabilities.generate import run_generate
    return await run_generate(state)


async def _revise(state: CompanionState) -> dict:
    from app.graphs.capabilities.revise import run_revise
    return await run_revise(state)
