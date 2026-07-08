# AI Agent Upgrade To-Do List

## Phase 1 — Fix Foundations
> Do these first before anything else

- [ ] **Build `pending_reflections` flush mechanism**
  - Persist learnings from each session to SQL so the agent actually evolves
  - Add crash-safe flushing so nothing is lost if the session ends abruptly
  - `tag: Memory`

- [ ] **Add `session_summaries` SQL table**
  - Store compressed summaries of past sessions (date, goal, decisions, artifacts made)
  - Load the last 3–5 summaries on session start so the agent remembers past conversations
  - `tag: Memory`

- [ ] **Add fast-path routing at entry**
  - Classify message complexity before running the full 5-call pipeline
  - Simple messages ("ok", "thanks", basic questions) should skip to 1–2 calls
  - Cuts 15–25s latency for most messages
  - `tag: Performance`

---

## Phase 2 — Make It Agentic
> Core upgrade — this is where the agent goes from pipeline to actually thinking

- [ ] **Replace linear flow with conditional LangGraph edges**
  - After REASON, add a routing node that decides:
    - Need more context → re-search RAG
    - Simple reply → skip directly to Act
    - Complex task → run full loop
  - Use `add_conditional_edges` in LangGraph
  - `tag: Architecture`

- [ ] **Give REASON node real decision power**
  - REASON should decide whether to call RAG, not a hardcoded score threshold (0.48)
  - Let it also decide: ask clarifying question? generate draft? loop back?
  - It should control what happens next, not just pass instructions downstream
  - `tag: Architecture`

- [ ] **Make REFLECT gate the output**
  - Give REFLECT the ability to reject a response and loop back (max 3 retries)
  - Right now it observes but doesn't block — it should be able to say "this answer isn't good enough"
  - `tag: Architecture`

- [ ] **Add working memory / scratchpad to LangGraph state**
  - Track task-level state within a conversation:
    - Current iteration count
    - Rejected angles so far
    - What's been tried
    - What's still unresolved
  - Different from chat history — this is the agent's internal task tracker
  - `tag: Memory`

---

## Phase 3 — Know the Creator Better
> Long-term value — the agent gets smarter about this specific creator over time

- [ ] **Add `content_log` SQL table**
  - Log every script, title, and topic brainstormed
  - Agent should know what the creator has already covered
  - Prevents suggesting repeated angles and topics over time
  - `tag: Memory`

- [ ] **Add planning node for complex tasks**
  - For scripts, deep brainstorms, and multi-step tasks — have the agent produce a work plan first
  - Example: "I'll generate 5 hook angles, pick the best 2, then expand one"
  - Makes the agent feel like it's actually thinking before executing
  - `tag: Architecture`

---

## Summary

| Phase | Focus | Tasks | Tags |
|---|---|---|---|
| Phase 1 | Fix foundations | 3 | Memory, Performance |
| Phase 2 | Make it agentic | 4 | Architecture, Memory |
| Phase 3 | Know the creator | 2 | Memory, Architecture |

**Total: 9 tasks**

---

## Key Principles to Keep in Mind

- **Save decisions and patterns, not raw conversations** — distill each session into structured memory
- **Purposeful looping only** — the agent loops when it genuinely needs to, not by default. Cap at 3–4 loops max with a fallback exit
- **Fast path vs deep path** — not every message needs the full pipeline. A simple classifier at entry saves significant latency and cost
- **REASON is the brain** — it should be the one making decisions, not a preprocessing step passing instructions to the next node
