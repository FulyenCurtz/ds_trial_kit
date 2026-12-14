# Trial Protocol & Objective Evaluation Rubric

> **Purpose:** Define exact execution rules, baseline-vs-trial measurements, privacy rails, and quantitative **Pass / Partial / Fail** criteria so any teammate—or any fresh work AI agent running `/trial-summary`—can judge objectively whether this workflow succeeded.

---

## 1. Experimental Design

- **Default Monthly Cap:** **\$100/month per participant** (configurable via `--budget` in `scripts/trial_telemetry.py`; pacing target `<= $5/workday` across 20 workdays).
- **Baseline (Zero Wasted Spend):** Historical per-API-call usage pulled directly from local `%USERPROFILE%\.copilot\session-store.db` (`assistant_usage_events`) over the `14` days preceding `--trial-start` (captures prior standard/multi-agent habits without spending credits re-running inefficient workflows).
- **Prompt Playbook:** See [docs/ask-prompts-playbook.md](ask-prompts-playbook.md) for the 1-page decision matrix on when to run each Ask-mode slash prompt.
- **Trial Sample Per Participant:** **6 real work tasks** in a Python + SQL / dbt codebase:
  - **4 Medium / High-Stakes Tasks** (feature pipeline PR, complex SQL/dbt model change, model training/eval update, or stakeholder/ROI analysis) — full protocol active.
  - **2 Low-Stakes Tasks** (ad-hoc pull, small cleanup, minor refactor) — fast single-thread path only (verifies the stakes gate actually avoids unnecessary overhead).

---

## 2. Stakes-Based Execution & Barbell Model Routing

| Stakes | Task Examples | Coding Model | Verification Ceremony |
| :--- | :--- | :--- | :--- |
| **Low** | Minor refactor, quick data pull, small doc/test tweak | Budget model (e.g., `gpt-6.1 terra`, `gemini 4 hydrogen`) | Single short thread + normal sanity check. **Skip** `/cold-audit` and `/hostile-check`. |
| **Medium** | Feature transform, multi-table SQL/dbt PR, pipeline refactor | Budget model in bounded turns (`<= 50k–80k` tok; `/rollover` if exceeded) | Run `ds_context_pack.py` (0 tokens) → fresh Ask-mode **`/cold-audit`** on frontier model. Use `/option-0` pre-code if design is non-trivial. |
| **High** | Prod model promotion, exec/Finance ROI claim, schema/KPI migration | Budget model (or frontier for 1–2 hard design turns) | `ds_context_pack.py` → fresh Ask-mode **`/cold-audit`** + fresh Ask-mode **`/hostile-check`** on frontier model. |

### Target \$100/Month Spend Pacing (Rule of Thumb)
- **~\$65/mo:** Bounded single-thread coding/SQL/dbt on budget models (upfront local probes, log redirection, early `50k–80k` rollovers, `3×`-repeat hard stops).
- **~\$25/mo:** Pre-packaged **1-shot stateless frontier Ask-mode turns** (`/cold-audit`, `/hostile-check`, `/option-0` — typically `$0.01–$0.15` each).
- **~\$10/mo:** Reserve for hard debugging where 2 frontier turns beat 20 budget-model retry turns.

---

## 3. Metrics Tracked (Objective Telemetry + Task Log)

1. **Automated Telemetry (`scripts/trial_telemetry.py report`):**
   - Mean & median **cost (`$`) and total tokens per session / per workday** (Baseline vs. Trial).
   - **Projected 20-workday monthly spend** vs. the **\$100** cap.
   - **Prompt cache hit rate** (`cached_input / total_input`, when reported by the DB) and **top-5 highest-cost sessions** (runaway-loop detector).
   - Model tier mix (% spend on budget vs. frontier models).
2. **Per-Task Qualitative & Quality Log (`trials/<handle>/trial-log.md`):**
   - **Silent Catches Pre-Merge / Pre-Readout:** Real defects caught by `/cold-audit`, `/hostile-check`, or test-tamper watch *after* the coding chat thought the work was ready (leakage, join fan-out, dbt grain bug, weakened assertion, confounded claim).
   - **Post-Merge / Reviewer Escapes:** Substantive bugs missed by the trial protocol and caught later in human PR review or production.
   - **Turns-to-Trusted-Merge:** Human steering turns from kickoff to merge-ready / readout-ready output.
   - **Guardrail Activations:** Count of `/rollover` resets, `3×`-repeat stops, and `/option-0` simplifications.
   - **Overhead / Friction Flag:** Honest note on any step that felt bureaucratic or produced false positives.

---

## 4. Objective Success / Failure Evaluation Rubric (For `/trial-summary`)

A work AI agent evaluating a participant's (or team's) completed trial MUST grade against these four criteria using primary numbers from `telemetry_report.md` and `trial-log.md`—never guessing or extrapolating missing fields:

| Criterion | **PASS** | **PARTIAL / TWEAK** | **FAIL** |
| :--- | :--- | :--- | :--- |
| **1. Budget Control (Primary)** | Projected 20-workday spend **`<= $100`** AND cost per session/day reduced **≥ 30%** vs. historical baseline (or already comfortably `< $60/mo` with zero runaway sessions). | Projected spend `<= $100` but `< 30%` reduction vs. baseline, OR 1–2 runaway sessions inflated spend despite clean median. | Projected spend **`> $100/mo`** OR higher per-task spend than historical baseline. |
| **2. Silent-Bug Catch Signal** | **≥ 2 real silent defects** (leakage, fan-out, test weakening, framing flaw) caught pre-merge/pre-readout across the 4 Medium/High tasks, with **`0` substantive post-audit escapes** AND low false-positive noise. | `1` real catch with `0` escapes, OR catches achieved with moderate false-positive noise that needs prompt tightening. | `0` catches AND `>= 1` substantive silent bug escaped to PR/prod, OR cold audits generated mostly style nitpicks. |
| **3. Overhead & Adoption Friction** | Low-stakes tasks skipped ceremony (`0` wasted cold audits); Medium/High overhead **`<= 5 min`** per task; participant rates workflow sustainable for daily team use. | Useful catches, but packager/rollover/prompt friction exceeded `10 min/task` or broke on repo quirks (fixable via tweak). | Participant abandoned steps mid-trial due to friction, or total cycle time slowed meaningfully without quality gain. |
| **4. Guardrail Integrity** | `0` un-disclosed test weakenings; `0` PII/proprietary leaks committed to trial logs; `copilot-instructions.md` stayed `< 60` lines (single instructions file verified). | Minor logging gaps (e.g., missing session IDs) that weaken attribution without safety breaches. | Proprietary data/PII committed, or builder silently softened tests/evals without escalation. |

### Overall Verdict Rule
- **ADOPT TEAM-WIDE (PASS):** Criteria 1 & 4 are `PASS`, and neither Criterion 2 nor 3 is `FAIL`.
- **ITERATE / TWEAK (PARTIAL):** Criterion 4 is `PASS`, and Criteria 1–3 show a clear fixable bottleneck (name the exact 1–2 changes).
- **REJECT / OPTION 0 (FAIL):** Criterion 1 fails (`> $100` pace with no improvement), Criterion 3 shows net slowdown with no catches, or Criterion 4 fails on data safety.

---

## 5. Privacy & Sanitization Rules (Mandatory Before Committing to `trials/`)

Because `trials/<handle>/` is committed and shared across the DS team:
- **NEVER commit** `.trial-kit/out/audit_packet.md`, raw SQL/Python code from proprietary repos, table/customer PII, raw sample rows, or `.copilot\session-store.db`.
- **DO commit** sanitized `trial-log.md` (abstract task summaries like *"Customer churn feature join refactor"*), aggregate `telemetry_report.md` (token counts, dollar totals, model names, timestamps), and sanitized `trial-verdict.md`.
- Every teammate is responsible for running `git status` and `git diff --staged` before pushing their `trials/<handle>/` branch/PR.
