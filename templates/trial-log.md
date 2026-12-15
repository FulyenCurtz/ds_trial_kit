# DS AI Workflow Trial Log (STRICTLY LOCAL — DO NOT COMMIT)

> **Privacy & Non-HR-Use Notice:** This file lives in `trials/local/` (`.gitignore`d) for your private self-evaluation of AI workflow habits. Never commit individual trial logs, telemetry reports, proprietary SQL/code, or PII to shared Git.  
> **Rubric Reference:** [docs/trial-protocol.md](../../docs/trial-protocol.md)

## Trial Metadata
- **Client (`PyCharm` / `Copilot CLI`):** `[PyCharm | Copilot CLI]`
- **Trial Start Date (Local):** `{{TRIAL_START}}`
- **Trial End Date (Local):** `[YYYY-MM-DD]`
- **Monthly Budget Cap:** `${{BUDGET}}` *(at `--usd-per-aic 0.01`, `100 USD ≈ 10,000 AIC`)*
- **Primary Coding Model(s) (Budget Tier):** `[e.g., gpt-6.1 terra / gemini 4 hydrogen]`
- **Audit / Design Model(s) (Frontier Tier):** `[e.g., frontier model in Ask mode]`
- **Day-1 Checks Verified:**
  - [ ] `python ./scripts/trial_telemetry.py inspect` verified `assistant_usage_events` columns (`total_nano_aiu`, `reasoning_tokens`, `turn_index`, subagent IDs) & `--usd-per-aic` rate
  - [ ] Day-1 coverage verified (1 Ask-mode turn incremented `assistant_usage_events` row count by `+1`)
  - [ ] `python ./scripts/trial_setup.py install --target-repo "<repo>" --verify` passed (`<60` lines, 4 Agent Skills under `.github/skills/`, clean `git status`, no JetBrains global-instruction bloat)
  - [ ] *(PyCharm only)* `Settings -> Tools -> GitHub Copilot` confirmed custom instructions & skills loaded (and active-file auto-context toggled OFF for cold audits)

---

## 6-Task Trial Log (`4` Medium/High + `2` Low-Stakes)

| Task ID | Date | Stakes (`Low`/`Med`/`High`) | Sanitized Task Summary | Coding Model | Session ID(s) | Audit Skills Used (`/option-0`, `/cold-audit`, `/hostile-check`) | Rollovers (`#`) | `3x`-Breakers (`#`) | Silent Catches Pre-Merge (`#`) | Post-Merge Escapes (`#`) | Turns to Merge | Overhead (`min`) | Key Catch / Friction Notes |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T1` | | `Med` | | | | | 0 | 0 | 0 | 0 | | | |
| `T2` | | `Med` | | | | | 0 | 0 | 0 | 0 | | | |
| `T3` | | `High` | | | | | 0 | 0 | 0 | 0 | | | |
| `T4` | | `Med` | | | | | 0 | 0 | 0 | 0 | | | |
| `T5` | | `Low` | | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |
| `T6` | | `Low` | | | | *(none — skipped per stakes gate)* | 0 | 0 | 0 | 0 | | 0 | |

---

## Guardrail Integrity Check (Fill Before Local `/trial-summary`)
- **Any undisclosed test / dbt schema weakening?** `No` / `Yes (explain)`
- **Any secret, PII, or proprietary code leaked or committed?** `No` / `Yes (explain)`
- **Final `.github/copilot-instructions.md` line count:** `[NN / 60 lines]`
- **Automated `session-store.db` logging verified on Day 1?** `Yes (PyCharm / Copilot CLI)` / `No (explain — triggers INCOMPLETE)`
- **Personal Qualitative Verdict (2–3 sentences):** `[Which habits saved real time or caught real bugs? Which felt like unnecessary friction? Would you keep using this daily?]`
