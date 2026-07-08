import json
import re
from app.config import settings
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

CLASSIFY_PROMPT = """Classify this user message into exactly one intent:

Message: "{message}"

Has previous script: {has_previous}

Intents:
- "generate": User wants to create a NEW script from scratch (by providing a URL or topic)
- "revise": User wants to MODIFY an existing script. Keywords like: benerin, revisi, ubah, ganti, edit, perbaiki, singkat, perpendek, tambah, kurang, hapus, fix, betulin, perbagus, rapihin, atau permintaan spesifik ke bagian script (scene, hook, ending, body)
- "discuss": User wants to chat, ask questions, brainstorm, or get feedback about the content/script

RULES:
1. If user pastes a URL → "generate"
2. If no previous script exists → can only be "generate" or "discuss"
3. If user explicitly asks to modify/improve/fix the script → "revise"
4. Otherwise → "discuss"

Return ONLY one word: generate, revise, or discuss"""


async def classify_intent(message: str, has_previous_script: bool) -> str:
    if re.match(r"^https?://", message.strip()):
        return "generate"

    if not has_previous_script:
        try:
            response = await client.chat.completions.create(
                model="deepseek-chat",
                messages=[{
                    "role": "system",
                    "content": "Classify user intent. Return ONE word: generate or discuss. Does user want to generate a script from scratch, or just chat?",
                }, {
                    "role": "user",
                    "content": CLASSIFY_PROMPT.format(
                        message=message[:300],
                        has_previous="no",
                    ),
                }],
                temperature=0.1,
                max_tokens=20,
            )
            result = response.choices[0].message.content.strip().lower()
            if "generate" in result:
                return "generate"
            return "discuss"
        except Exception:
            return "discuss"

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{
                "role": "system",
                "content": "Classify user intent into ONE word: discuss or revise. User has already generated a script. Does the user want to revise/modify it, or just chat about it?",
            }, {
                "role": "user",
                "content": CLASSIFY_PROMPT.format(
                    message=message[:300],
                    has_previous="yes",
                ),
            }],
            temperature=0.1,
            max_tokens=20,
        )
        result = response.choices[0].message.content.strip().lower()
        if "revise" in result:
            return "revise"
        if "generate" in result:
            return "generate"
        return "discuss"
    except Exception:
        return "discuss"
