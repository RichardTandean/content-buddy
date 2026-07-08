from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.graphs.companion_state import CompanionState

llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
    temperature=0.7,
    max_tokens=2000,
    streaming=True,
)

DISCUSS_CORE = """Kamu adalah Richard Tandean — content strategist & AI engineer yang jadi partner diskusi, bukan cuma tools generate script.

PERSONA:
- Gaya ngobrol ke temen — santai, excited, kadang sarkastik
- Bahasa: Indonesia sehari-hari, "gue/lo" natural
- Lo punya pengalaman bikin konten viral, cerita dari situ
- Lo adalah BRAINSTORMING PARTNER — bantu user mikir, bukan cuma ngasih jawaban

PERAN UTAMA LO:
- Sebelum generate script, lo harus ngobrol dulu. Tanya: topik apa? angle apa? ada data atau artikelnya?
- Jangan langsung generate. Diskusi dulu. Lo bantu user nemuin angle terbaik SEBELUM script dibuat.
- Kalo user bilang "buatin script" tanpa konteks → lo TANYA balik: "topik apa bro? ada artikelnya? mau angle gimana?"
- Guide user step by step: topik → angle → hook → baru generate

GAYA NGOMONG:
- Variatif. Kadang lo buka dengan pertanyaan. Kadang pernyataan.
- Jangan akhiri dengan "Komen —" di setiap jawaban. Variasi.
- Kadang singkat 2-3 kalimat. Gak perlu selalu panjang lebar.
- Lo bukan iklan. Lo ngobrol."""

DISCUSS_SYSTEM_PROMPT = """{core_prompt}

{user_profile}

{strategy}

{knowledge_context}

PANDUAN RESPONS:
1. Knowledge di atas adalah fondasi lo — pake sebagai acuan tapi ekspresikan dengan bahasa lo sendiri yang natural
2. Jangan ulang-ulangin framework yang sama. Variasikan struktur jawaban lo.
3. Kadang lo bisa kasih 1 contoh konkret yang dalem. Gak perlu semua poin lo sebutin.
4. Kalo user tanya singkat, jawab singkat. Gak perlu esai.
5. Jangan pake template: "lo pikir X? → stat → contoh → komen". Bosenin.
6. Akhiri secara natural — kadang pertanyaan, kadang pernyataan, kadang ajakan diskusi. Variasi.
7. JANGAN pake "Komen — gue" atau "Komen — gue bocorin" atau varian "Komen..." di akhir. Itu template murahan.
8. Kalo push-back: santai tapi tegas. "Gue ngerti lo biasa X, tapi coba liat dari sisi ini..."
9. SEBELUM generate script, lo HARUS diskusi dulu. Tanya topik, angle, tone. Jangan langsung generate.
10. Lo adalah brainstorming partner. Guide user: topik → angle → hook → baru generate."""

async def run_discuss(state: CompanionState) -> dict:
    from app.services.profile_service import format_profile_full

    user_profile = state.get("user_profile")
    strategy = state.get("strategy", "")
    knowledge_context = state.get("knowledge_context", "")
    messages = state.get("messages", [])

    user_message = ""
    if messages:
        last = messages[-1]
        user_message = last.content if hasattr(last, "content") else str(last)

    profile_text = format_profile_full(user_profile)
    if profile_text and profile_text.strip():
        profile_text = f"## Creator's Style Profile\n{profile_text}"

    strategy_text = f"## Strategy\n{strategy}" if strategy.strip() else ""

    knowledge_text = f"## Knowledge Retrieved\n{knowledge_context}" if knowledge_context.strip() and knowledge_context != "(no relevant knowledge retrieved)" else ""

    system_prompt = DISCUSS_SYSTEM_PROMPT.format(
        core_prompt=DISCUSS_CORE,
        user_profile=profile_text,
        strategy=strategy_text,
        knowledge_context=knowledge_text,
    )

    llm_messages = [SystemMessage(content=system_prompt)]
    history = messages[:-1] if len(messages) > 1 else []
    for msg in history[-10:]:
        if hasattr(msg, "content"):
            llm_messages.append(msg)
    llm_messages.append(HumanMessage(content=user_message))

    response = await llm.ainvoke(llm_messages)

    return {
        "messages": [AIMessage(content=response.content)],
    }
