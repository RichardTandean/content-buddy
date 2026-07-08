import json
from typing import AsyncGenerator
from app.tools.knowledge import ALL_TOOLS

TOOL_MAP = {tool.name: tool for tool in ALL_TOOLS}


async def execute_tools(
    tool_names: list[str],
) -> AsyncGenerator[str, None]:
    knowledge_blocks = []

    yield _sse("status", "loading_tools")

    for name in tool_names:
        tool = TOOL_MAP.get(name)
        if not tool:
            continue

        yield _sse("tool_load", None, {"tool": name})

        try:
            result = tool.invoke({})
            knowledge_blocks.append(result)
        except Exception as e:
            knowledge_blocks.append(f"[Error loading {name}: {str(e)}]")

    combined = "\n\n---\n\n".join(knowledge_blocks)
    yield _sse("knowledge_ready", None, {
        "tools_used": tool_names,
        "knowledge": combined,
    })


def execute_tools_sync(tool_names: list[str]) -> tuple[str, list[str]]:
    knowledge_blocks = []
    executed = []

    for name in tool_names:
        tool = TOOL_MAP.get(name)
        if not tool:
            continue
        try:
            result = tool.invoke({})
            knowledge_blocks.append(result)
            executed.append(name)
        except Exception:
            pass

    combined = "\n\n---\n\n".join(knowledge_blocks)
    return combined, executed


def _sse(event_type: str, message: str | None = None, extra: dict | None = None) -> str:
    payload: dict = {"type": event_type}
    if event_type == "status":
        payload["status"] = message or ""
    elif event_type == "tool_load":
        payload["tool"] = extra.get("tool", "") if extra else ""
    if extra:
        payload.update(extra)
    return f"data: {json.dumps(payload)}\n\n"
