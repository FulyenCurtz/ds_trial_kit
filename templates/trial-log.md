# DS AI Workflow Trial Log — `{{PARTICIPANT}}`

> **Sanitization Rule (Mandatory Before Committing):** Keep task summaries abstract (zero PII, zero customer names, zero proprietary SQL/code snippets).  
> **Rubric Reference:** [docs/trial-protocol.md](../../docs/trial-protocol.md)

## Trial Metadata
- **Participant Handle:** `{{PARTICIPANT}}`
- **Trial Start Date (UTC):** `{{TRIAL_START}}`
- **Trial End Date (UTC):** `[YYYY-MM-DD]`
- **Monthly Budget Cap:** `${{BUDGET}}`
- **Primary Coding Model(s) (Budget Tier):** `[e.g., gpt-6.1 terra / gemini 4 hydrogen]`
- **Audit / Design Model(s) (Frontier Tier):** `[e.g., frontier model in Ask mode]`
- **Day-1 Checks Verified:**
  - [ ] `scripts/trial_telemetry.py inspect` verified `assistant_usage_events` columns
  - [ ] `scripts/install_overlay.ps1 -Verify` passed (`<60` lines, clean `git status`)
  - [ ] VS Code `Chat: Open Customizations` confirmed only **1** workspace instructions file loaded

---

## 6-Task Trial Log (`4` Medium/High + `2` Low-Stakes)

| Task ID | Date | Stakes (`Low`/`Med`/`High`) | Sanitized Task Summary | Coding Model | Audit Prompts Used (`/option-0`, `/cold-audit`, `/hostile-check`) | Rollovers (`#`) | `3x`-Breakers (`#`) | Silent Catches Pre-Merge (`#`) | Post-Merge Escapes (`#`) | Turns to Merge | Overhead (`min`) | Key Catch / Friction Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T1` | | `Med` | | | | 0 | 0 | 0 | 0 | | | |
| `T2` | | `Med` | | | | 0 | 0 | 0 | 0 | | | |
| `T3` | | `High` | | | | 0 | 0 | 0 | 0 | | | |
| `T4` | | `Med` | | | | 0 | 0 | 0 | 0 | | | |
| `T5` | | `Low` | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |
| `T6` | | `Low` | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |

---

## Guardrail Integrity Check (Fill Before `/trial-summary`)
- **Any undisclosed test / dbt schema weakening?** `No` / `Yes (explain)`
- **Any PII or proprietary code committed to this repo?** `No`
- **Final `.github/copilot-instructions.md` line count:** `[NN / 60 lines]`
- **Participant Qualitative Verdict (2–3 sentences):** `[Which habits saved real time or caught real bugs? Which felt like unnecessary friction? Would you keep using this daily?]`
