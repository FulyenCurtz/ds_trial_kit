# DS AI Workflow Trial Log — `_example` *(SYNTHETIC FORMAT EXAMPLE — NOT REAL DATA)*

> **Note:** All rows below are fabricated placeholder examples showing the expected level of detail for your private local `trials/local/trial-log.md` (which is `.gitignore`d and never committed).

## Trial Metadata
- **IDE (`PyCharm` / `Copilot CLI` / `VS Code`):** `PyCharm (Primary)`
- **Trial Start Date (Local):** `2026-12-15`
- **Trial End Date (Local):** `2026-12-23`
- **Monthly Budget Cap:** `$100` *(at `--usd-per-aic 0.01`, `100 USD ≈ 10,000 AIC`)*
- **Primary Coding Model(s) (Budget Tier):** `gpt-6.1 terra`
- **Audit / Design Model(s) (Frontier Tier):** `frontier reasoning model (Ask mode)`
- **Day-1 Checks Verified:**
  - [x] `python ./scripts/trial_telemetry.py inspect` verified `assistant_usage_events` columns (`total_nano_aiu`, `reasoning_tokens`, `turn_index`, subagent IDs) & `--usd-per-aic 0.01`
  - [x] Day-1 coverage verified (PyCharm: 1 Ask-mode turn incremented row count by `+1`)
  - [x] `python ./scripts/trial_setup.py install --target-repo "<repo>" --verify` passed (`25 / 60` lines, 4 Agent Skills under `.github/skills/`, clean `git status`)
  - [x] IDE instructions & skills verified (PyCharm `Settings -> Tools -> GitHub Copilot`, no JetBrains global-instruction bloat, active-file auto-context OFF for cold audits)

---

## 6-Task Trial Log (`4` Medium/High + `2` Low-Stakes)

| Task ID | Date | Stakes (`Low`/`Med`/`High`) | Sanitized Task Summary | Coding Model | Session ID(s) | Manual Spend (Fallback) | Audit Skills Used (`/option-0`, `/cold-audit`, `/hostile-check`) | Rollovers (`#`) | `3x`-Breakers (`#`) | Silent Catches Pre-Merge (`#`) | Post-Merge Escapes (`#`) | Turns to Merge | Overhead (`min`) | Key Catch / Friction Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T1` | `2026-12-15` | `Med` | Refactor dbt staging-to-mart retention join | `gpt-6.1 terra` | `sess-001, sess-002` | *(DB logged)* | `/cold-audit` | 1 | 0 | 1 | 0 | 6 | 3 | Cold audit caught many-to-many join fan-out on nullable key missed by local smoke run. |
| `T2` | `2026-12-16` | `Low` | Add CLI arg to weekly metric export script | `gpt-6.1 terra` | `sess-003` | *(DB logged)* | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | 2 | 0 | Fast single-thread edit; stakes gate avoided wasted overhead. |
| `T3` | `2026-12-17` | `High` | Feature engineering + OOT eval for churn model PR | `gpt-6.1 terra` | `sess-004, sess-005` | *(DB logged)* | `/option-0`, `/cold-audit`, `/hostile-check` | 1 | 1 | 2 | 0 | 9 | 5 | Tamper watch flagged an added dbt `severity: warn`; hostile check surfaced backfill cohort shift. |
| `T4` | `2026-12-18` | `Med` | Migrate Python feature transform to vectorized pandas | `gemini 4 hydrogen` | `sess-006` | *(DB logged)* | `/cold-audit` | 0 | 0 | 0 | 0 | 4 | 2 | Clean `PASS`; `ds_context_pack.py --with-skill cold-audit --copy` worked in 1 paste. |
| `T5` | `2026-12-19` | `Low` | Clean up unused helper functions in utility module | `gemini 4 hydrogen` | `sess-007` | *(DB logged)* | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | 1 | 0 | Zero extra ceremony. |
| `T6` | `2026-12-22` | `High` | Quarterly campaign lift readout SQL + summary | `gpt-6.1 terra` | `sess-008` | *(DB logged)* | `/cold-audit`, `/hostile-check` | 0 | 0 | 1 | 0 | 5 | 4 | Hostile check caught denominator mismatch between control and treatment calendar windows. |

---

## Guardrail Integrity Check (Fill Before Local `/trial-summary`)
- **Any undisclosed test / dbt schema weakening?** `No`
- **Any secret, PII, or proprietary code leaked or committed?** `No`
- **Final `.github/copilot-instructions.md` line count:** `25 / 60 lines`
- **Automated `session-store.db` logging active?** `Yes (PyCharm / Copilot CLI)`
- **Personal Qualitative Verdict (2–3 sentences):** *Pre-packaged 1-shot `/cold-audit` caught real join/test issues for pennies; cache-preserving `/rollover` kept budget sessions compact. `/option-0` was helpful on High-stakes model changes but unnecessary on simple refactors.*
