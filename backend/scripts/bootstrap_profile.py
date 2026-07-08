import asyncio
import glob
import json
import os
import sys

from openai import AsyncOpenAI

DEFAULT_INPUT_DIR = "scripts/existing"

ANALYZER_PROMPT = """Analyze these TikTok scripts and extract the writer's style profile.

Scripts:
{scripts}

Extract and return as JSON ONLY (no markdown, no explanation):
{{
  "vocabulary": {{
    "preferred_words": [],
    "avoided_words": [],
    "signature_phrases": [],
    "number_style": ""
  }},
  "sentence_style": {{
    "avg_length": "",
    "structure": "",
    "opening_pattern": "",
    "emotional_approach": ""
  }},
  "transition_style": {{
    "between_scenes": "",
    "logical_flow": "",
    "transition_phrases": []
  }},
  "deep_principles": [],
  "hook_patterns": {{
    "preferred_types": [],
    "opening_formula": "",
    "avoided_approaches": []
  }}
}}

Rules:
- Be specific. Use actual examples and quotes from the scripts.
- Do not generalize. If you see "Bayangin duit lo ilang", quote it.
- preferred_words: words used frequently and feel natural in the writing
- avoided_words: formal/stiff words notably absent
- signature_phrases: recurring phrases unique to this writer
- avg_length: "short (< 8 words)", "medium", or "long"
- emotional_approach: e.g. "shock-first", "empathy-first", "curiosity-first"
- preferred_types: e.g. "fear", "curiosity", "shock-number", "negative", "transformation"
- deep_principles: 3-7 principles like "show don't tell — never say 'gila', show why it's gila"

Return JSON only."""


def load_scripts(input_dir: str) -> list[tuple[str, str]]:
    pattern = os.path.join(input_dir, "*")
    files = sorted(glob.glob(pattern))
    files = [f for f in files if os.path.isfile(f) and not f.endswith((".gitkeep", ".md"))]

    scripts = []
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fh:
                content = fh.read().strip()
            if content:
                scripts.append((os.path.basename(f), content))
        except (UnicodeDecodeError, OSError) as e:
            print(f"  ! Skipped {f}: {e}")

    return scripts


def _strip_code_fence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1] if "\n" in raw else raw
        raw = raw.rsplit("\n```", 1)[0] if "\n```" in raw else raw
    return raw.strip()


async def analyze_scripts(scripts: list[tuple[str, str]]) -> dict:
    from app.config import settings

    client = AsyncOpenAI(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
    )

    combined = "\n\n---SCRIPT---\n\n".join(
        f"# {name}\n\n{content}" for name, content in scripts
    )

    response = await client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": ANALYZER_PROMPT.format(scripts=combined)}],
        temperature=0.2,
        max_tokens=3000,
    )

    raw = _strip_code_fence(response.choices[0].message.content)
    profile = json.loads(raw)
    profile["feedback_log"] = []
    return profile


async def bootstrap(input_dir: str = DEFAULT_INPUT_DIR):
    from app.database import async_session
    from app.services.profile_service import save_user_profile

    if not os.path.isdir(input_dir):
        print(f"Input dir not found: {input_dir}")
        sys.exit(1)

    scripts = load_scripts(input_dir)
    if not scripts:
        print(f"No script files found in {input_dir}/")
        print("Drop your existing TikTok scripts as .txt files there, then re-run.")
        sys.exit(1)

    print(f"Loaded {len(scripts)} scripts:")
    for name, content in scripts:
        print(f"  - {name} ({len(content)} chars)")

    print(f"\nAnalyzing scripts...")
    profile = await analyze_scripts(scripts)

    print(f"\nExtracted profile:")
    print(json.dumps(profile, ensure_ascii=False, indent=2))

    async with async_session() as db:
        await save_user_profile(db, profile)

    print(f"\nProfile saved to user_profile table (id='default').")


if __name__ == "__main__":
    input_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_INPUT_DIR
    asyncio.run(bootstrap(input_dir))
