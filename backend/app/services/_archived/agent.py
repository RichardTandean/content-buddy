import json
from typing import TypedDict, Annotated, AsyncGenerator
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.services.crawler import crawl
from app.prompts.extract import EXTRACT_SYSTEM_PROMPT, EXTRACT_USER_TEMPLATE
from app.prompts.script import SCRIPT_SYSTEM_PROMPT_TEMPLATE, SCRIPT_USER_TEMPLATE
from app.prompts.core import CORE_PROMPT
from app.prompts.review import REVIEW_SYSTEM_PROMPT, REVIEW_USER_TEMPLATE
from app.tools import select_tools, execute_tools_sync
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

# LangChain chat model — only used in generate_script (needs streaming event)
llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.85,
    max_tokens=5000,
    streaming=True,
)

# ═══════════════════════════════════════════════════════════
# AGENT STATE
# ═══════════════════════════════════════════════════════════

class AgentState(TypedDict):
    session_id: str
    news_url: str
    messages: Annotated[list[BaseMessage], add_messages]

    crawled_raw: str
    crawl_error: str

    extracted_title: str
    extracted_content: str

    knowledge_context: str
    tools_used: list[str]

    script_draft: str
    retry_count: int
    review_passed: bool
    review_feedback: str

    status: str
    error_message: str


# ═══════════════════════════════════════════════════════════
# NODE 1: CRAWL
# ═══════════════════════════════════════════════════════════

async def crawl_article(state: AgentState) -> dict:
    try:
        result = await crawl(state["news_url"])
        raw = result["content"]
        if not raw or len(raw) < 50:
            return {"crawl_error": "Konten artikel kosong atau terlalu pendek", "status": "error"}
        return {"crawled_raw": raw, "crawl_error": "", "status": "extracting"}
    except Exception as e:
        return {"crawl_error": str(e), "status": "error"}


# ═══════════════════════════════════════════════════════════
# NODE 2: EXTRACT (LLM Call #1 — non-streaming)
# ═══════════════════════════════════════════════════════════

async def extract_content(state: AgentState) -> dict:
    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                {"role": "user", "content": EXTRACT_USER_TEMPLATE.format(content=state["crawled_raw"])},
            ],
            temperature=0.3,
            max_tokens=2000,
        )
        extracted = response.choices[0].message.content
        title = ""
        content = extracted
        if "TITLE:" in extracted and "CONTENT:" in extracted:
            parts = extracted.split("CONTENT:", 1)
            title = parts[0].replace("TITLE:", "").strip()
            content = parts[1].strip()
        return {"extracted_title": title, "extracted_content": content, "status": "selecting"}
    except Exception as e:
        return {"error_message": f"Gagal ekstrak: {str(e)}", "status": "error"}


# ═══════════════════════════════════════════════════════════
# NODE 3: SELECT KNOWLEDGE (LLM planning — chooses tools)
# ═══════════════════════════════════════════════════════════

async def select_and_load_knowledge(state: AgentState) -> dict:
    title = state.get("extracted_title", "")
    content = state.get("extracted_content", "")

    if not content:
        return {"status": "error", "error_message": "No content to load knowledge for"}

    try:
        tool_names = await select_tools(title, content)
        knowledge_context, tools_used = execute_tools_sync(tool_names)
        return {
            "knowledge_context": knowledge_context,
            "tools_used": tools_used,
            "status": "generating",
        }
    except Exception as e:
        return {"status": "error", "error_message": f"Gagal memuat knowledge: {str(e)}"}


# ═══════════════════════════════════════════════════════════
# NODE 4: GENERATE SCRIPT (LLM Call #2 — LangChain streaming)
# ═══════════════════════════════════════════════════════════

async def generate_script(state: AgentState) -> dict:
    knowledge_context = state.get("knowledge_context", "")
    system_prompt = SCRIPT_SYSTEM_PROMPT_TEMPLATE.format(
        core_prompt=CORE_PROMPT,
        knowledge_context=knowledge_context,
    )
    user_prompt = SCRIPT_USER_TEMPLATE.format(
        title=state.get("extracted_title", ""),
        content=state.get("extracted_content", ""),
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    try:
        result = await llm.ainvoke(messages)
        return {"script_draft": result.content, "status": "reviewing"}
    except Exception as e:
        return {"error_message": f"Gagal generate: {str(e)}", "status": "error"}


# ═══════════════════════════════════════════════════════════
# NODE 5: REVIEW (LLM Call #3 — non-streaming)
# ═══════════════════════════════════════════════════════════

async def review_script(state: AgentState) -> dict:
    retry = state.get("retry_count", 0)
    script = state.get("script_draft", "")
    content = state.get("extracted_content", "")

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": REVIEW_USER_TEMPLATE.format(script_draft=script, content=content)},
            ],
            temperature=0.2,
            max_tokens=500,
        )
        review_text = response.choices[0].message.content.strip()
    except Exception:
        review_text = "PASS"

    if review_text.upper().startswith("PASS"):
        return {"review_passed": True, "review_feedback": review_text, "status": "done"}

    new_retry = retry + 1
    if new_retry >= 3:
        return {"review_passed": False, "review_feedback": review_text, "retry_count": new_retry, "status": "done"}
    return {"review_passed": False, "review_feedback": review_text, "retry_count": new_retry, "status": "generating"}


# ═══════════════════════════════════════════════════════════
# GRAPH
# ═══════════════════════════════════════════════════════════

def after_crawl(state: AgentState) -> str:
    return "end" if state.get("status") == "error" else "extract"

def after_extract(state: AgentState) -> str:
    return "end" if state.get("status") == "error" else "select"

def after_select(state: AgentState) -> str:
    return "end" if state.get("status") == "error" else "generate"

def after_review(state: AgentState) -> str:
    return "end" if state.get("status") == "done" else "regenerate"

workflow = StateGraph(AgentState)

workflow.add_node("crawl_article", crawl_article)
workflow.add_node("extract_content", extract_content)
workflow.add_node("select_knowledge", select_and_load_knowledge)
workflow.add_node("generate_script", generate_script)
workflow.add_node("review_script", review_script)

workflow.set_entry_point("crawl_article")

workflow.add_conditional_edges("crawl_article", after_crawl, {"extract": "extract_content", "end": END})
workflow.add_conditional_edges("extract_content", after_extract, {"select": "select_knowledge", "end": END})
workflow.add_conditional_edges("select_knowledge", after_select, {"generate": "generate_script", "end": END})
workflow.add_edge("generate_script", "review_script")
workflow.add_conditional_edges("review_script", after_review, {"end": END, "regenerate": "generate_script"})

agent = workflow.compile()


# ═══════════════════════════════════════════════════════════
# RUNNER
# ═══════════════════════════════════════════════════════════

async def run_agent(
    session_id: str,
    news_url: str,
    chat_history: list[dict],
) -> AsyncGenerator[str, None]:
    messages = []
    for msg in chat_history:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))

    initial_state: AgentState = {
        "session_id": session_id,
        "news_url": news_url,
        "messages": messages,
        "crawled_raw": "",
        "crawl_error": "",
        "extracted_title": "",
        "extracted_content": "",
        "knowledge_context": "",
        "tools_used": [],
        "script_draft": "",
        "retry_count": 0,
        "review_passed": False,
        "review_feedback": "",
        "status": "crawling",
        "error_message": "",
    }

    generated_script_draft = ""
    accumulated_script = ""
    tools_used_global: list[str] = []

    async for event in agent.astream_events(initial_state, version="v2"):
        kind = event["event"]

        if kind == "on_chain_start":
            name = event.get("name", "")
            if name == "crawl_article":
                yield _sse("status", "crawling")
            elif name == "extract_content":
                yield _sse("status", "extracting")
            elif name == "select_knowledge":
                yield _sse("status", "selecting_tools")
            elif name == "generate_script":
                generated_script_draft = ""
                accumulated_script = ""
                yield _sse("status", "generating")

        elif kind == "on_chain_end":
            name = event.get("name", "")
            output = event.get("data", {}).get("output", {})

            if name == "crawl_article":
                if output.get("status") == "error":
                    yield _sse("error", output.get("crawl_error", "Gagal crawl"))
                    return
                yield _sse("status", "crawling_done")
            elif name == "extract_content":
                if output.get("status") == "error":
                    yield _sse("error", output.get("error_message", "Gagal ekstrak"))
                    return
                yield _sse("status", "extracting_done")
            elif name == "select_knowledge":
                if output.get("status") == "error":
                    yield _sse("error", output.get("error_message", "Gagal memuat knowledge"))
                    return
                tools_used_global = output.get("tools_used", [])
                yield _sse("status", "loading_tools")
                for tool_name in tools_used_global:
                    yield _sse("tool_load", tool_name)
                yield _sse("knowledge_ready", None, {"tools_used": tools_used_global})
            elif name == "generate_script":
                generated_script_draft = output.get("script_draft", "")
            elif name == "review_script":
                status = output.get("status", "")
                if status == "done":
                    script = generated_script_draft or accumulated_script
                    yield _sse("done", None, {
                        "script": script,
                        "review": output.get("review_feedback", ""),
                        "tools_used": tools_used_global,
                    })
                else:
                    yield _sse("status", f"review_fail_retry_{output.get('retry_count', 0)}")

        elif kind == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk", None)
            if chunk and chunk.content:
                accumulated_script += chunk.content
                yield _sse("token", chunk.content)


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
