# DS AI Workflow Trial Log — `_example` *(SYNTHETIC FORMAT EXAMPLE — NOT REAL DATA)*

> **Note:** All rows below are fabricated placeholder examples showing the expected level of sanitization and detail. Exclude `trials/_example/` when running team rollups.

## Trial Metadata
- **Participant Handle:** `_example`
- **Trial Start Date (UTC):** `2026-12-15`
- **Trial End Date (UTC):** `2026-12-23`
- **Monthly Budget Cap:** `$100`
- **Primary Coding Model(s) (Budget Tier):** `gpt-6.1 terra`
- **Audit / Design Model(s) (Frontier Tier):** `frontier reasoning model (Ask mode)`
- **Day-1 Checks Verified:**
  - [x] `scripts/trial_telemetry.py inspect` verified `assistant_usage_events` columns
  - [x] `scripts/install_overlay.ps1 -Verify` passed (`34 / 60` lines, clean `git status`)
  - [x] VS Code `Chat: Open Customizations` confirmed only **1** workspace instructions file loaded

---

## 6-Task Trial Log (`4` Medium/High + `2` Low-Stakes)

| Task ID | Date | Stakes (`Low`/`Med`/`High`) | Sanitized Task Summary | Coding Model | Audit Prompts Used (`/option-0`, `/cold-audit`, `/hostile-check`) | Rollovers (`#`) | `3x`-Breakers (`#`) | Silent Catches Pre-Merge (`#`) | Post-Merge Escapes (`#`) | Turns to Merge | Overhead (`min`) | Key Catch / Friction Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T1` | `2026-12-15` | `Med` | Refactor dbt staging-to-mart retention join | `gpt-6.1 terra` | `/cold-audit` | 1 | 0 | 1 | 0 | 6 | 3 | Cold audit caught many-to-many join fan-out on nullable key missed by local smoke run. |
| `T2` | `2026-12-16` | `Low` | Add CLI arg to weekly metric export script | `gpt-6.1 terra` | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | 2 | 0 | Fast single-thread edit; stakes gate avoided wasted overhead. |
| `T3` | `2026-12-17` | `High` | Feature engineering + OOT eval for churn model PR | `gpt-6.1 terra` | `/option-0`, `/cold-audit`, `/hostile-check` | 1 | 1 | 2 | 0 | 9 | 5 | Test-tamper watch flagged a dropped `not_null` dbt test; hostile check surfaced backfill cohort shift. |
| `T4` | `2026-12-18` | `Med` | Migrate Python feature transform to vectorized pandas | `gemini 4 hydrogen` | `/cold-audit` | 0 | 0 | 0 | 0 | 4 | 2 | Clean `PASS`; `ds_context_pack.py` ran in 2 seconds. |
| `T5` | `2026-12-19` | `Low` | Clean up unused helper functions in utility module | `gemini 4 hydrogen` | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | 1 | 0 | Zero extra ceremony. |
| `T6` | `2026-12-22` | `High` | Quarterly campaign lift readout SQL + summary | `gpt-6.1 terra` | `/cold-audit`, `/hostile-check` | 0 | 0 | 1 | 0 | 5 | 4 | Hostile check caught denominator mismatch between control and treatment calendar windows. |

---

## Guardrail Integrity Check (Fill Before `/trial-summary`)
- **Any undisclosed test / dbt schema weakening?** `No`
- **Any PII or proprietary code committed to this repo?** `No`
- **Final `.github/copilot-instructions.md` line count:** `34 / 60 lines`
- **Participant Qualitative Verdict (2–3 sentences):** *Pre-packaged 1-shot `/cold-audit` caught real join/test issues for pennies; `/rollover` kept budget sessions compact. `/option-0` was helpful on High-stakes model changes but unnecessary on simple refactors.*
