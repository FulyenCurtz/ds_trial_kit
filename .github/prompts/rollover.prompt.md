---
name: "rollover"
description: "Generate a <=15-line Pointer-Only Rollover Card in the current chat around ~50k-80k tokens / 12-15 turns without busting prompt cache."
argument-hint: "Optional: name the current git HEAD SHA or next concrete subtask"
---

**Do NOT call any tools, run terminal commands, or edit files on this turn.** *(This prompt intentionally stays in your current chat mode without stripping tool definitions so the existing conversation's KV prompt cache stays warm.)*

This chat is being retired proactively to protect API token budget and prevent context drift.

Produce a **strictly `<= 15`-line Pointer-Only Rollover Card** that I can paste as Turn 1 of a fresh chat.

### Hard Rules
1. **Pointers Only — Zero Pasted Bloat:** Do NOT copy code blocks, file contents, long narratives, or unverified metrics from earlier turns. Point to exact file paths and commands so the fresh chat reads live ground truth directly.
2. **Preserve Verbatim Intent:** Keep the human's original business/metric ask intact without widening scope.
3. **Copy-or-Abstain:** Only cite file paths, branch names, or commit SHAs that appeared verbatim in this conversation; mark anything uncertain as `[VERIFY FROM DISK]`.

### Output Format (Single Fenced Block, `<= 15` Lines)
- `Goal & Verbatim Stakeholder Intent:` 1–2 lines
- `Branch / HEAD / Eval Cmd:` exact branch, SHA (or `[VERIFY]`), and test command
- `Active Files (read live):` comma-separated exact paths
- `Done So Far:` 1–2 concise facts (paths/outcomes only)
- `Next Concrete Step:` 1 exact subtask
- `Open Decisions / Blockers:` any unresolved human call (or `None`)
- `Perishable Caveats:` temporary gotchas with expiry condition (or `None`)
