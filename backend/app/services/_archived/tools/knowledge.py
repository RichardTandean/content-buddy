from langchain_core.tools import tool


@tool
def get_hook_knowledge() -> str:
    """HOOK WRITING: Retrieve knowledge about TikTok script hooks.

    4 hook types with examples:
    - Kasih Janji (promise value)
    - Pain Point (relate to audience problem)
    - Transformasi (from X to Y)
    - Negative Hook (provocative/contrarian)

    Requirements: specific numbers, visual connection, personal & specific.
    Use when: writing or improving hooks/intros for scripts.
    """
    from app.prompts.hook import HOOK_KNOWLEDGE
    return HOOK_KNOWLEDGE


@tool
def get_foreshadow_knowledge() -> str:
    """FORESHADOW: Retrieve knowledge about foreshadow techniques.

    3 types: Langkah-Langkah (structure preview), FOMO (tease value),
    Janji di Akhir (promise a reveal later).

    Rule: must deliver what is promised. Use sparingly.
    Use when: hook needs extra punch, or script needs curiosity gap.
    """
    from app.prompts.foreshadow import FORESHADOW_KNOWLEDGE
    return FORESHADOW_KNOWLEDGE


@tool
def get_body_knowledge() -> str:
    """BODY WRITING: Retrieve knowledge about script body patterns and retention.

    2 patterns: Problem-Solution, Story Arc (recommended for retention).
    Techniques: Data Stacking (small→big), Emotional Arc (shock→build→insight→relief),
    Retention: Curiosity Gap, Contrast, Pacing, Pattern Interrupt, Reward Loop.

    Use when: writing body sections, structuring content flow, maximizing retention.
    """
    from app.prompts.body import BODY_KNOWLEDGE
    return BODY_KNOWLEDGE


@tool
def get_ending_knowledge() -> str:
    """ENDING TYPES: Retrieve knowledge about TikTok script endings.

    3 types: CTA (specific call to action), Result (impactful conclusion),
    Loop (connects back to hook for circular feel).
    Bonus: Twist (unexpected reveal).

    CRITICAL RULE: ending MUST deliver what hook promised.
    Use when: writing or improving endings, ensuring narrative closure.
    """
    from app.prompts.ending import ENDING_KNOWLEDGE
    return ENDING_KNOWLEDGE


@tool
def get_visual_rules() -> str:
    """VISUAL RULES: Retrieve rules for writing visual descriptions.

    Visuals must be: specific (max 5 words), descriptive, match audio.
    BAD: "grafik" -> GOOD: "grafik garis IHSG menukik -3% warna merah"

    Use when: writing visual descriptions for any scene.
    """
    from app.prompts.visual import VISUAL_RULES
    return VISUAL_RULES


@tool
def get_format_rules() -> str:
    """FORMAT RULES: Retrieve mandatory output format specification.

    Sections: HOOK / FORESHADOW / BODY / ENDING (as labels).
    Per scene: (Visual: description) + "[Audio dialogue]".
    Audio: 1 short sentence, max 12 words, 3-4 seconds read time.
    No markdown formatting in output.

    Use when: generating or formatting scripts, ensuring correct structure.
    """
    from app.prompts.format import FORMAT_RULES
    return FORMAT_RULES


@tool
def get_review_checklist() -> str:
    """REVIEW CHECKLIST: 10-point Mega Creator quality checklist.

    Checks: hook impact, visual-audio sync, data stacking, emotional journey,
    language (conversational), body focus, ending delivery, factual accuracy,
    retention, visual specificity.

    PASS if score >= 7/10, otherwise FAIL with specific fix suggestions.
    Use when: self-reviewing scripts, checking quality, responding to user QA.
    """
    from app.prompts.review import REVIEW_SYSTEM_PROMPT
    return REVIEW_SYSTEM_PROMPT


ALL_TOOLS: list = [
    get_hook_knowledge,
    get_foreshadow_knowledge,
    get_body_knowledge,
    get_ending_knowledge,
    get_visual_rules,
    get_format_rules,
    get_review_checklist,
]
