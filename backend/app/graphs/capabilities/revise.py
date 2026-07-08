import time
from datetime import datetime, timezone

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState, Artifact

llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.85,
    max_tokens=5000,
    streaming=True,
)

REVISE_SYSTEM_PROMPT = """{core_prompt}

REVISION MODE — Kamu lagi ngerjain revisi script berdasarkan feedback user.

## Creator's Style Profile
{user_profile}

## Strategy for This Revision
{strategy}

## Knowledge Retrieved
{knowledge_context}

SCRIPT SEBELUMNYA:
{current_script}

FEEDBACK USER:
{user_message}

ATURAN:
1. Ikuti strategy — terutama vocabulary guide
2. HANYA ubah yang diminta — jangan rewrite semuanya
3. Pertahanin scene structure kecuali diminta ubah
4. Jaga signature phrases dan style creator
5. Kalo revisi konflik sama sesuatu yang udah bagus, catat singkat tapi tetep eksekusi revisi
6. Output harus script LENGKAP (format HOOK/FORESHADOW/BODY/ENDING)
7. Fakta/angka harus tetep akurat — jangan halusinasi data baru
8. Audio per scene tetep 1 kalimat pendek, maks 12 kata
9. JANGAN gunakan markdown formatting"""


async def run_revise(state: CompanionState) -> dict:
    from app.prompts.core import CORE_PROMPT
    from app.services.profile_service import format_profile_full
    from app.graphs.capabilities.generate import _parse_scenes, _extract_hook_type

    user_profile = state.get("user_profile")
    strategy = state.get("strategy", "")
    knowledge_context = state.get("knowledge_context", "")
    artifact = state.get("current_artifact")
    messages = state.get("messages", [])
    session_id = state.get("session_id", "")

    user_message = ""
    if messages:
        last = messages[-1]
        user_message = last.content if hasattr(last, "content") else str(last)

    current_script = artifact.content if artifact else "(no script)"
    profile_text = format_profile_full(user_profile)

    system_prompt = REVISE_SYSTEM_PROMPT.format(
        core_prompt=CORE_PROMPT,
        user_profile=profile_text,
        strategy=strategy,
        knowledge_context=knowledge_context,
        current_script=current_script,
        user_message=user_message,
    )

    response = await llm.ainvoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Revisi script berdasarkan: \"{user_message}\""),
    ])

    new_content = response.content

    if artifact and session_id:
        new_scenes = _parse_scenes(new_content)
        new_version = (artifact.version or 1) + 1
        new_id = f"{artifact.id}_v{new_version}_{int(time.time())}"
        new_metadata = dict(artifact.metadata or {})
        new_metadata["hook_type"] = _extract_hook_type(new_scenes)
        new_metadata["revision_request"] = user_message[:200]

        new_artifact = Artifact(
            id=new_id,
            type=artifact.type,
            content=new_content,
            scenes=new_scenes,
            metadata=new_metadata,
            version=new_version,
            parent_id=artifact.id,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        from app.database import async_session
        from app.services.artifact_store import save_artifact
        async with async_session() as db:
            await save_artifact(
                db,
                artifact_id=new_id,
                session_id=session_id,
                content=new_content,
                type_=artifact.type,
                scenes=new_scenes,
                metadata=new_metadata,
                version=new_version,
                parent_id=artifact.id,
            )

        return {
            "messages": [AIMessage(content=new_content, additional_kwargs={"artifact_id": new_id})],
            "current_artifact": new_artifact,
        }

    return {
        "messages": [AIMessage(content=new_content)],
    }

