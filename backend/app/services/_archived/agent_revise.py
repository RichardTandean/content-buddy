import json
from typing import AsyncGenerator

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.prompts.core import CORE_PROMPT
from app.prompts.revision import REVISION_SYSTEM_PROMPT, REVISION_USER_TEMPLATE
from app.tools import select_tools, execute_tools_sync

llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.85,
    max_tokens=5000,
    streaming=True,
)


async def run_revision(
    session_id: str,
    user_message: str,
    chat_history: list[dict],
) -> AsyncGenerator[str, None]:
    previous_script = _get_last_script(chat_history)

    yield _sse("status", "selecting_tools")
    tool_names = await select_tools(
        task="revise",
        user_message=user_message,
        script_preview=previous_script[:800],
    )

    yield _sse("status", "loading_tools")
    knowledge_context, tools_used = execute_tools_sync(tool_names)

    for tool_name in tools_used:
        yield _sse("tool_load", tool_name)
    yield _sse("knowledge_ready", None, {"tools_used": tools_used})

    system_prompt = REVISION_SYSTEM_PROMPT.format(
        core_prompt=CORE_PROMPT,
        previous_script=previous_script,
        user_feedback=user_message,
        knowledge_context=knowledge_context,
    )
    user_prompt = REVISION_USER_TEMPLATE.format(
        user_feedback=user_message,
        previous_script=previous_script,
    )

    yield _sse("status", "revising")

    accumulated = ""
    try:
        async for chunk in llm.astream([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]):
            if chunk.content:
                accumulated += chunk.content
                yield _sse("token", chunk.content)
    except Exception as e:
        yield _sse("error", str(e))
        return

    yield _sse("done", None, {
        "script": accumulated,
        "tools_used": tools_used,
    })


def _get_last_script(chat_history: list[dict]) -> str:
    for msg in reversed(chat_history):
        if msg["role"] == "assistant" and msg["content"].strip():
            return msg["content"]
    return "(no previous script)"


def _sse(event_type: str, message: str | None = None, extra: dict | None = None) -> str:
    payload: dict = {"type": event_type}
    if event_type == "status":
        payload["status"] = message or ""
    elif event_type == "error":
        payload["message"] = message or ""
    elif event_type == "token":
        payload["content"] = message or ""
    elif event_type == "tool_load":
        payload["tool"] = message or ""
    if extra:
        payload.update(extra)
    return f"data: {json.dumps(payload)}\n\n"
