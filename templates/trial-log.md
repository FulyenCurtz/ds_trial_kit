# DS AI Workflow Trial Log (STRICTLY LOCAL — DO NOT COMMIT)

> **Privacy & Non-HR-Use Notice:** This file lives in `trials/local/` (`.gitignore`d) for your private self-evaluation of AI workflow habits. Never commit individual trial logs, telemetry reports, proprietary SQL/code, or PII to shared Git.  
> **Rubric Reference:** [docs/trial-protocol.md](../../docs/trial-protocol.md)

## Trial Metadata
- **Trial Start Date (Local):** `{{TRIAL_START}}`
- **Trial End Date (Local):** `[YYYY-MM-DD]`
- **Monthly Budget Cap:** `${{BUDGET}}`
- **Primary Coding Model(s) (Budget Tier):** `[e.g., gpt-6.1 terra / gemini 4 hydrogen]`
- **Audit / Design Model(s) (Frontier Tier):** `[e.g., frontier model in Ask mode]`
- **Day-1 Checks Verified:**
  - [ ] `python ./scripts/trial_telemetry.py inspect` verified `assistant_usage_events` columns & cost units
  - [ ] Day-1 Ask-mode coverage verified (1 Ask-mode turn incremented row count — or noted manual fallback below)
  - [ ] `python ./scripts/trial_setup.py install --target-repo "<repo>" --verify` passed (`<60` lines, clean `git status`)
  - [ ] VS Code `Chat: Open Customizations` confirmed only **1** workspace instructions file loaded

---

## 6-Task Trial Log (`4` Medium/High + `2` Low-Stakes)

| Task ID | Date | Stakes (`Low`/`Med`/`High`) | Sanitized Task Summary | Coding Model | Session ID(s) | Manual Spend (Fallback) | Audit Prompts Used (`/option-0`, `/cold-audit`, `/hostile-check`) | Rollovers (`#`) | `3x`-Breakers (`#`) | Silent Catches Pre-Merge (`#`) | Post-Merge Escapes (`#`) | Turns to Merge | Overhead (`min`) | Key Catch / Friction Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T1` | | `Med` | | | | | | 0 | 0 | 0 | 0 | | | |
| `T2` | | `Med` | | | | | | 0 | 0 | 0 | 0 | | | |
| `T3` | | `High` | | | | | | 0 | 0 | 0 | 0 | | | |
| `T4` | | `Med` | | | | | | 0 | 0 | 0 | 0 | | | |
| `T5` | | `Low` | | | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |
| `T6` | | `Low` | | | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |

---

## Guardrail Integrity Check (Fill Before Local `/trial-summary`)
- **Any undisclosed test / dbt schema weakening?** `No` / `Yes (explain)`
- **Any secret, PII, or proprietary code leaked or committed?** `No`
- **Final `.github/copilot-instructions.md` line count:** `[NN / 60 lines]`
- **Ask-mode calls confirmed logged in `session-store.db`?** `Yes` / `No (used Manual Spend column)`
- **Personal Qualitative Verdict (2–3 sentences):** `[Which habits saved real time or caught real bugs? Which felt like unnecessary friction? Would you keep using this daily?]`
