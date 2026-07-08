import json
import re
import time
from datetime import datetime, timezone

from openai import AsyncOpenAI
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState, Artifact

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

generate_llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.85,
    max_tokens=5000,
    streaming=True,
)


def _extract_url(text: str) -> str | None:
    match = re.search(r"https?://\S+", text)
    return match.group(0).rstrip(".,;:") if match else None


def _extract_topic(text: str) -> str:
    trigger_words = ["soal ", "tentang ", "topik ", "konten "]
    for word in trigger_words:
        if word in text.lower():
            return text.lower().split(word)[-1].split(".")[0].strip()[:60]
    return text.strip()[:60]


def _extract_hook_type(scenes: dict) -> str:
    hook_scenes = scenes.get("hook", [])
    for scene in hook_scenes:
        audio = scene.get("audio", "").lower()
        if any(w in audio for w in ["bayangin", "lo nggak", "hati-hati", "awas"]):
            return "fear"
        if any(w in audio for w in ["ada", "kenapa", "siapa", "gimana"]):
            return "curiosity"
    return "unknown"


def _parse_scenes(script: str) -> dict:
    scenes = {"hook": [], "foreshadow": [], "body": [], "ending": []}
    current_section = None
    current_scene: dict = {}

    has_sections = any(
        h in script.upper() for h in ["HOOK", "BODY", "ENDING"]
    )

    for line in script.split("\n"):
        line = line.strip()
        if not line:
            if current_scene and current_scene.get("audio"):
                section = current_section if current_section else "body"
                scenes[section].append(current_scene)
                current_scene = {}
            continue

        upper = line.upper()
        if upper in ("HOOK", "HOOK:"):
            current_section = "hook"
            continue
        elif upper in ("FORESHADOW", "FORESHADOW:"):
            current_section = "foreshadow"
            continue
        elif upper in ("BODY", "BODY:"):
            current_section = "body"
            continue
        elif upper in ("ENDING", "ENDING:"):
            current_section = "ending"
            continue

        is_scene_start = (
            re.match(r"^\d+\.", line)
            or line.lower().startswith("scene")
            or re.match(r"^\[Scene\s*\d+\]", line)
        )
        if is_scene_start:
            if current_scene and current_scene.get("audio"):
                section = current_section if current_section else "body"
                scenes[section].append(current_scene)
            current_scene = {}
            if current_section is None and not has_sections:
                current_section = "body"
        elif re.match(r"^\(?Visual\)?\s*:", line, re.IGNORECASE):
            visual = re.sub(r"^\(?Visual\)?\s*:\s*", "", line, flags=re.IGNORECASE)
            if visual.endswith(")"):
                visual = visual[:-1]
            current_scene["visual"] = visual.strip()
        elif re.match(r"^(Audio|\[Audio)", line, re.IGNORECASE):
            audio = re.sub(r"^\[?Audio\]?\s*:?\s*-?\s*", "", line, flags=re.IGNORECASE)
            current_scene["audio"] = audio.strip()
        elif line.startswith('"') and current_scene and not current_scene.get("audio"):
            quoted = line.strip('"').strip()
            if quoted:
                current_scene["audio"] = quoted

    if current_scene and current_scene.get("audio"):
        section = current_section if current_section else "body"
        scenes[section].append(current_scene)

    return scenes


async def run_generate(state: CompanionState) -> dict:
    from app.services.crawler import crawl
    from app.prompts.extract import EXTRACT_SYSTEM_PROMPT, EXTRACT_USER_TEMPLATE
    from app.prompts.script import SCRIPT_SYSTEM_PROMPT_TEMPLATE, SCRIPT_USER_TEMPLATE
    from app.prompts.core import CORE_PROMPT
    from app.prompts.review import REVIEW_SYSTEM_PROMPT, REVIEW_USER_TEMPLATE

    messages = state.get("messages", [])
    user_message = ""
    if messages:
        last = messages[-1]
        user_message = last.content if hasattr(last, "content") else str(last)

    url = _extract_url(user_message)
    strategy = state.get("strategy", "")
    knowledge_context = state.get("knowledge_context", "")

    extracted_title = ""
    extracted_content = ""

    if url:
        try:
            result = await crawl(url)
            raw = result.get("content", "")
            if raw and len(raw) >= 50:
                response = await client.chat.completions.create(
                    model="deepseek-chat",
                    messages=[
                        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                        {"role": "user", "content": EXTRACT_USER_TEMPLATE.format(content=raw)},
                    ],
                    temperature=0.3,
                    max_tokens=2000,
                )
                extracted = response.choices[0].message.content
                if "TITLE:" in extracted and "CONTENT:" in extracted:
                    parts = extracted.split("CONTENT:", 1)
                    extracted_title = parts[0].replace("TITLE:", "").strip()
                    extracted_content = parts[1].strip()
                else:
                    extracted_content = extracted
        except Exception:
            extracted_content = user_message.replace(url, "").strip() if url else user_message

    if not extracted_content:
        extracted_content = user_message

    if not extracted_title:
        extracted_title = _extract_topic(user_message)

    if not url and len(user_message.strip().split()) < 5:
        return {
            "messages": [AIMessage(
                content="Bro, lo minta script tapi gue butuh konteks.\n\nPilih salah satu:\n1. Kirim link artikel yang mau lo jadiin script\n2. Atau jelasin: topik apa, angle apa, tone-nya gimana\n\nKalo cuma 'buatin script' doang, gue nebak-nebak.",
            )],
        }


    script_draft = ""
    for retry in range(3):
        full_knowledge = knowledge_context or ""
        if "FORMAT OUTPUT" not in full_knowledge.upper():
            from app.prompts.format import FORMAT_RULES
            full_knowledge = (full_knowledge + "\n\n" + FORMAT_RULES).strip()

        system_prompt = SCRIPT_SYSTEM_PROMPT_TEMPLATE.format(
            core_prompt=CORE_PROMPT,
            knowledge_context=f"{full_knowledge}\n\n## Strategy:\n{strategy}",
        )
        user_prompt = SCRIPT_USER_TEMPLATE.format(
            title=extracted_title,
            content=extracted_content,
        )

        result = await generate_llm.ainvoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        script_draft = result.content

        review_response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": REVIEW_USER_TEMPLATE.format(
                    script_draft=script_draft,
                    content=extracted_content,
                )},
            ],
            temperature=0.2,
            max_tokens=500,
        )
        review_text = review_response.choices[0].message.content.strip()

        if review_text.upper().startswith("PASS"):
            break
        if retry == 2:
            pass

    scenes = _parse_scenes(script_draft)
    artifact_id = f"scr_{int(time.time())}"
    topic = extracted_title or _extract_topic(user_message)

    artifact = Artifact(
        id=artifact_id,
        type="script",
        content=script_draft,
        scenes=scenes,
        metadata={
            "topic": topic,
            "hook_type": _extract_hook_type(scenes),
            "strategy_used": strategy[:200] if strategy else "",
        },
        version=1,
        created_at=datetime.now(timezone.utc).isoformat(),
        parent_id=None,
    )

    session_id = state.get("session_id", "")
    if session_id:
        from app.database import async_session
        from app.services.artifact_store import save_artifact
        async with async_session() as db:
            await save_artifact(
                db,
                artifact_id=artifact_id,
                session_id=session_id,
                content=script_draft,
                type_="script",
                scenes=scenes,
                metadata=artifact.metadata,
                version=1,
                parent_id=None,
            )

    return {
        "messages": [AIMessage(
            content=script_draft,
            additional_kwargs={"artifact_id": artifact_id},
        )],
        "current_artifact": artifact,
    }
