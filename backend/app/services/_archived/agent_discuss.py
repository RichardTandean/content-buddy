import json
from typing import AsyncGenerator

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.prompts.core import CORE_PROMPT
from app.prompts.discussion import DISCUSSION_SYSTEM_PROMPT, DISCUSSION_USER_TEMPLATE
from app.tools import select_tools, execute_tools_sync

llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.85,
    max_tokens=1500,
    streaming=True,
)


async def run_discussion(
    session_id: str,
    user_message: str,
    chat_history: list[dict],
) -> AsyncGenerator[str, None]:
    messages = []
    for msg in chat_history[:-1]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))

    chat_summary = _build_chat_summary(chat_history[:-1])

    yield _sse("status", "selecting_tools")
    tool_names = await select_tools(
        task="discuss",
        user_message=user_message,
        chat_context=chat_summary,
    )
    knowledge_context, tools_used = execute_tools_sync(tool_names)

    yield _sse("status", "loading_tools")
    for tool_name in tools_used:
        yield _sse("tool_load", tool_name)
    yield _sse("knowledge_ready", None, {"tools_used": tools_used})

    system_prompt = DISCUSSION_SYSTEM_PROMPT.format(
        core_prompt=CORE_PROMPT,
        knowledge_context=knowledge_context,
    )
    user_prompt = DISCUSSION_USER_TEMPLATE.format(
        user_message=user_message,
        chat_summary=chat_summary,
    )

    yield _sse("status", "discussing")

    accumulated = ""
    try:
        async for chunk in llm.astream([
            SystemMessage(content=system_prompt),
            *messages,
            HumanMessage(content=user_prompt),
        ]):
            if chunk.content:
                accumulated += chunk.content
                yield _sse("token", chunk.content)
    except Exception as e:
        yield _sse("error", str(e))
        return

    yield _sse("done", None, {
        "response": accumulated,
        "tools_used": tools_used,
    })



def _build_chat_summary(chat_history: list[dict]) -> str:
    if not chat_history:
        return "(belum ada chat history)"

    lines = []
    for msg in chat_history[-6:]:
        role = "User" if msg["role"] == "user" else "AI"
        preview = msg["content"][:200]
        lines.append(f"[{role}] {preview}")
    return "\n".join(lines)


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
