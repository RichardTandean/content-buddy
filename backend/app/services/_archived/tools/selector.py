import json
from app.config import settings
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

TOOL_DESCRIPTIONS = {
    "get_hook_knowledge": "Hook writing techniques (4 types, examples, requirements)",
    "get_foreshadow_knowledge": "Foreshadow techniques (3 types, curiosity gap strategies)",
    "get_body_knowledge": "Body patterns, data stacking, emotional arc, retention techniques",
    "get_ending_knowledge": "Ending types (CTA, Result, Loop), narrative closure rules",
    "get_visual_rules": "Visual description rules (specific, max 5 words, match audio)",
    "get_format_rules": "Script output format (HOOK/BODY/ENDING structure, scene format)",
    "get_review_checklist": "10-point quality review checklist (Mega Creator standard)",
}

SELECTOR_GENERATE_PROMPT = """You are a tool selector for a TikTok script writing agent.

Article title: {title}
Article excerpt: {excerpt}

Available tools:
{tool_list}

Which tools does the agent need to write a HIGH RETENTION, HIGH QUALITY script from this article?

Rules:
1. get_format_rules and get_visual_rules are ALWAYS needed for script generation
2. get_hook_knowledge and get_ending_knowledge are ALWAYS needed for script generation
3. get_foreshadow_knowledge is OPTIONAL - only if article is complex/long enough to benefit from a curiosity gap section
4. get_body_knowledge is RECOMMENDED for most articles (retention techniques)
5. get_review_checklist is for REVIEW tasks only

Return ONLY a JSON array of tool names: ["tool1", "tool2", ...]"""

SELECTOR_DISCUSS_PROMPT = """You are a tool selector for a TikTok script discussion.

User question: {question}
Chat context: {context}

Available tools:
{tool_list}

Which knowledge tools would help answer this user's question?

Rules:
1. If user asks about hooks/intro → get_hook_knowledge
2. If user asks about content flow/structure → get_body_knowledge
3. If user asks about endings → get_ending_knowledge
4. If user asks about visual descriptions → get_visual_rules
5. If user asks about format → get_format_rules
6. If user asks about foreshadow/curiosity → get_foreshadow_knowledge
7. If user asks about quality/review → get_review_checklist
8. If vague/general question → load get_hook_knowledge + get_body_knowledge
9. Only load what's actually needed — don't load irrelevant tools

Return ONLY a JSON array of tool names: ["tool1", ...]"""

SELECTOR_REVISE_PROMPT = """You are a tool selector for script revision.

Revision request: {request}
Previous script preview: {preview}

Available tools:
{tool_list}

Which knowledge tools are needed to PROPERLY revise this script?

Rules:
1. get_format_rules and get_visual_rules are ALWAYS needed for script revision
2. get_hook_knowledge and get_ending_knowledge are ALWAYS needed (revision must maintain quality)
3. get_body_knowledge is RECOMMENDED — revision often involves body/flow changes
4. get_foreshadow_knowledge is OPTIONAL — only if revision involves curiosity/teaser sections
5. get_review_checklist is for quality review only

Return ONLY a JSON array of tool names: ["tool1", "tool2", ...]"""


async def select_tools(
    title: str = "",
    content: str = "",
    task: str = "generate",
    user_message: str = "",
    chat_context: str = "",
    script_preview: str = "",
) -> list[str]:
    if task == "review":
        return ["get_review_checklist"]

    if task == "discuss":
        return await _select_discuss(user_message, chat_context)

    if task == "revise":
        return await _select_revise(user_message, script_preview)

    return await _select_generate(title, content)


async def _select_generate(title: str, content: str) -> list[str]:
    tool_list = _tool_list_text(exclude=["get_review_checklist"])

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "user",
                "content": SELECTOR_GENERATE_PROMPT.format(
                    title=title[:200],
                    excerpt=content[:800],
                    tool_list=tool_list,
                )
            }],
            temperature=0.2,
            max_tokens=150,
        )
        raw = response.choices[0].message.content.strip()
        return _parse_tool_list(raw)
    except Exception:
        pass

    return _all_generate_tools()


async def _select_discuss(user_message: str, chat_context: str) -> list[str]:
    tool_list = _tool_list_text()

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "user",
                "content": SELECTOR_DISCUSS_PROMPT.format(
                    question=user_message[:300],
                    context=chat_context[:500],
                    tool_list=tool_list,
                )
            }],
            temperature=0.2,
            max_tokens=150,
        )
        raw = response.choices[0].message.content.strip()
        return _parse_tool_list(raw)
    except Exception:
        pass

    return ["get_hook_knowledge", "get_body_knowledge"]


async def _select_revise(user_message: str, script_preview: str) -> list[str]:
    tool_list = _tool_list_text(exclude=["get_review_checklist"])

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "user",
                "content": SELECTOR_REVISE_PROMPT.format(
                    request=user_message[:300],
                    preview=script_preview[:500],
                    tool_list=tool_list,
                )
            }],
            temperature=0.2,
            max_tokens=150,
        )
        raw = response.choices[0].message.content.strip()
        return _parse_tool_list(raw)
    except Exception:
        pass

    return _all_generate_tools()


def _tool_list_text(exclude: list[str] | None = None) -> str:
    exclude = exclude or []
    return "\n".join(
        f"- {name}: {desc}"
        for name, desc in TOOL_DESCRIPTIONS.items()
        if name not in exclude
    )


def _parse_tool_list(raw: str) -> list[str]:
    start = raw.find("[")
    end = raw.rfind("]") + 1
    if start >= 0 and end > start:
        return json.loads(raw[start:end])
    return _all_generate_tools()


def _all_generate_tools() -> list[str]:
    return [
        "get_hook_knowledge",
        "get_foreshadow_knowledge",
        "get_body_knowledge",
        "get_ending_knowledge",
        "get_visual_rules",
        "get_format_rules",
    ]
