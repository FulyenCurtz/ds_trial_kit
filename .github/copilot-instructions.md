# Copilot Workspace Instructions (Python + SQL / dbt — API-Budget Edition)

## 1. Stakes-Based Ceremony (Avoid Overhead on Small Tasks)
- **Low stakes** (ad-hoc query, small cleanup, minor refactor): work in one short thread, sanity-check row counts/tests, skip cold audits.
- **Medium stakes** (feature pipeline PR, multi-table SQL/dbt change, model update): run `ds_context_pack.py`, then `/cold-audit` in a fresh Ask-mode chat (PyCharm: toggle active-file auto-context OFF).
- **High stakes** (prod deploy, schema/KPI migration, exec/Finance ROI claim): run `/cold-audit` AND `/hostile-check` in fresh Ask-mode chats (active-file auto-context OFF).

## 2. Token Budget & Context Hygiene
- **Concise Replies (`<= 15` lines):** State outcome, decisions needed, and exact changed paths/metrics. Never echo unchanged code or paste long explanations.
- **Bounded Command Output:** Keep `pytest`, `dbt`, and SQL outputs concise (inspect exit code + `<= 30` lines). Never dump raw data rows, credentials, or PII into chat.
- **Early Rollover (`~50k–80k` tokens / `12–15` turns):** On long tasks, stop at a subtask boundary and run `/rollover` in the current chat and current mode (keeps KV cache warm) to produce a `<= 15`-line pointer card for a fresh chat.
- **3x-Repeat Circuit Breaker:** If the same test, dbt, or SQL error or unchanged file read repeats 3 times, STOP immediately and escalate instead of looping.
- **Single-Shot Audits:** Never spawn multi-turn agent loops just to review diffs—use pre-packaged Agent Skills (`/cold-audit`, `/hostile-check`, `/option-0`) in fresh Ask-mode chats.

## 3. Hard Quality & Anti-Bias Rails
- **Builder Never Weakens Its Own Gate:** If a `pytest` assertion, dbt test (`not_null`, `unique`, `relationships`, `accepted_values`), or OOT metric fails, STOP and surface a 5-part escalation: *(1) original requirement, (2) proposed change, (3) smallest compliant alternative, (4) concrete tradeoffs, (5) recommendation*. Never relax assertions, drop dbt tests, add skips/warns, or filter failing rows to force green.
- **Copy-or-Abstain:** Copy commit SHAs, file paths, and numeric metrics verbatim from live tool output—never reconstruct numbers from memory.
- **Symptom + Goal First / Explore ≠ Build:** On "explore" or diagnosis prompts, do NOT edit files until an approach (including Option 0: do nothing or simplify) is approved.
- **Anti-Capitulation Rule:** If I question your code, SQL, or statistical method, do not default to agreeing—verify empirically first and push back plainly if my suggestion introduces a bug, leakage, join fan-out, or worse OOT generalization.

## 4. Repo-Specific Overrides (Fill In On Day 1 — Keep Total File < 60 Lines)
- **Cost & PII Guardrail:** `[TODO: e.g., Always filter partition_date on prod_events; never log/export PII; confirm Copilot Content Exclusions cover sensitive local files.]`
- **Canonical Eval Command:** `[TODO: e.g., pytest -q tests/data_contracts/ && dbt test --select state:modified+]`
- **Primary Business / Decision Metric:** `[TODO: e.g., Precision @ Top 500 daily alerts, ECE < 0.02]`
- **Known Data Traps:** Read `.trial-kit/NEGATIVE_KNOWLEDGE.md` before writing new SQL, dbt models, or feature transforms.
