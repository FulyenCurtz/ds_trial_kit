# Trial Protocol & Objective Evaluation Rubric

> **Purpose:** Define exact execution rules, baseline-vs-trial measurements, ethical & privacy boundaries, and quantitative **Pass / Partial / Fail** criteria so any participant—or any fresh work AI agent running `/trial-summary` locally—can judge objectively whether this workflow reduces token usage/spend while catching silent bugs.

---

## 1. Experimental Design

- **Supported Trial Clients:** **PyCharm + GitHub Copilot plugin** and **GitHub Copilot CLI**. Both automatically log every LLM call into local `%USERPROFILE%\.copilot\session-store.db` (`assistant_usage_events`), including `total_nano_aiu`, `request_multiplier`, `input_tokens`, `cache_read_tokens`, `output_tokens`, `reasoning_tokens`, `turn_index`, `agent_id`, and `parent_tool_call_id`. *(Why the trial excludes other IDEs without automated `assistant_usage_events` logging: see [docs/research-foundations.md §4](research-foundations.md#4-why-this-trial-scopes-to-pycharm--copilot-cli-only-post-trial-deployment-plan); broader IDE support will be reintroduced in the deployed toolkit once the workflow design passes.)*
- **Default Monthly Cap:** **$100/month per participant** (configurable via `--budget` in `scripts/trial_telemetry.py`; pacing target `<= $5/workday` across 20 workdays — equivalent to `~500 AIC/workday` or `~10,000 AIC/month` at `--usd-per-aic 0.01`, where `1e9 total_nano_aiu = 1 AIC`). Always verify your organization's USD/AIC rate before comparing against a USD cap!
- **Baseline (Zero Wasted Spend):** Historical per-API-call usage is pulled directly from `%USERPROFILE%\.copilot\session-store.db` (`assistant_usage_events`) over the `14` days preceding `--trial-start` using local-timezone active-day bucketing (captures prior habits without spending credits re-running inefficient workflows).
- **Mandatory Day-1 Telemetry Coverage Check:** Before Task 1, run `python ./scripts/trial_telemetry.py inspect`, execute **1 short Ask-mode turn** in PyCharm Copilot (or Copilot CLI), and re-run `inspect` to confirm:
  1. Row count incremented by `+1` (confirming automated `assistant_usage_events` logging is active on your build before starting Task 1);
  2. Primary billing column (`total_nano_aiu` → `AIC` + `Est. USD @ --usd-per-aic`, or `USD` / non-USD units) and cache-token convention (`included` vs. `additive` — empirically confirmed `included` on PyCharm Copilot).
- **Skills Playbook:** See [docs/skills-playbook.md](skills-playbook.md) for the 1-page decision matrix and walkthroughs for all 5 Agent Skills.
- **Trial Sample Per Participant:** **6 real work tasks** in a Python + SQL / dbt codebase:
  - **4 Medium / High-Stakes Tasks** (feature pipeline PR, complex SQL/dbt model change, model training/eval update, or stakeholder/ROI analysis) — full protocol active.
  - **2 Low-Stakes Tasks** (ad-hoc pull, small cleanup, minor refactor) — fast single-thread path only (verifies the stakes gate actually avoids unnecessary overhead).

---

## 2. Stakes-Based Execution & Barbell Model Routing

| Stakes | Task Examples | Coding Model | Verification Ceremony |
| :--- | :--- | :--- | :--- |
| **Low** | Minor refactor, quick data pull, small doc/test tweak | Budget model (e.g., `gpt-6.1 terra`, `gemini 4 hydrogen`) | Single short thread + normal sanity check. **Skip** `/cold-audit` and `/hostile-check`. |
| **Medium** | Feature transform, multi-table SQL/dbt PR, pipeline refactor | Budget model in bounded turns (`<= 50k–80k` tok / `12–15` turns; `/rollover` in same mode if exceeded) | Run `ds_context_pack.py` (0 tokens, read-only diff + DLP redactor; optional `--with-skill cold-audit --copy`) → fresh manual **Ask-mode** **`/cold-audit`** on frontier model (PyCharm: active-file auto-context **OFF**). Use `/option-0` pre-code if design is non-trivial. |
| **High** | Prod model promotion, exec/Finance ROI claim, schema/KPI migration | Budget model (or frontier for 1–2 hard design turns) | `ds_context_pack.py` → fresh manual **Ask-mode** **`/cold-audit`** + fresh manual **Ask-mode** **`/hostile-check`** on frontier model (PyCharm: active-file auto-context **OFF**). |

### Target $100/Month Spend Pacing (Rule of Thumb)
- **~$65/mo:** Bounded single-thread coding/SQL/dbt on budget models (concise replies, bounded log inspection, early `50k–80k` / `12–15` turn rollovers, `3×`-repeat hard stops).
- **~$25/mo:** Pre-packaged **1-shot stateless frontier Ask-mode skills** (`/cold-audit`, `/hostile-check`, `/option-0` — typically `~$0.01–$0.15` each).
- **~$10/mo:** Reserve for hard debugging where 2 frontier turns beat 20 budget-model retry turns.

---

## 3. Metrics Tracked (Private Local Telemetry + Task Log)

1. **Automated Telemetry (`scripts/trial_telemetry.py report` — Strictly Local):**
   - **Billing Spend (`total_nano_aiu` → `AIC` & `Est. USD`):** Mean & median AIC / Est. USD and total tokens per session and per local workday (Baseline vs. Trial; optional `--session-id` filter to isolate trial sessions from unrelated repos), plus `request_multiplier` as secondary billing metadata when present.
   - **Projected 20-workday monthly pace** vs. the **$100** cap (clearly reporting both AIC and Est. USD at `--usd-per-aic`, default `$0.01/AIC`).
   - **Prompt cache hit rate** (`included` vs. `additive` auto-detection to prevent double-counting), **`reasoning_tokens`**, **median/max `turn_index` per session** (rollover adherence check), **subagent vs. main-thread spend share** (`parent_tool_call_id` / `agent_id`), and **top-5 highest-spend sessions** (private runaway-loop detector).
   - Model tier mix (% spend on budget vs. frontier models).
2. **Per-Task Qualitative & Quality Log (`trials/local/trial-log.md` — Strictly Local):**
   - **Client (`PyCharm` / `Copilot CLI`) & `Session ID(s)`:** Enables exact trial-session attribution (`--session-id`) when filtering `trial_telemetry.py report`.
   - **Silent Catches Pre-Merge / Pre-Readout:** Real defects caught by `/cold-audit`, `/hostile-check`, or bidirectional test-tamper watch *after* the coding chat thought the work was ready (leakage, join fan-out, dbt grain bug, weakened/skipped assertion, confounded claim).
   - **Post-Merge / Reviewer Escapes:** Substantive bugs missed by the trial protocol and caught later in human PR review or production.
   - **Turns-to-Trusted-Merge:** Human steering turns from kickoff to merge-ready / readout-ready output.
   - **Guardrail Activations:** Count of `/rollover` resets, `3×`-repeat stops, and `/option-0` simplifications.
   - **Overhead / Friction Flag:** Honest note on any step that felt bureaucratic or produced false positives.

---

## 4. Objective Success / Failure Evaluation Rubric (For Local `/trial-summary`)

A fresh work AI agent evaluating a completed local trial MUST grade against these four criteria using primary numbers from `trials/local/telemetry_report.md` and `trials/local/trial-log.md`—never guessing or extrapolating missing fields or mismatched cost units:

| Criterion | **PASS** | **PARTIAL / TWEAK** | **FAIL** |
| :--- | :--- | :--- | :--- |
| **1. Budget Control (Primary)** | Verified Est. USD / USD projected 20-workday spend **`<= $100`** (at verified `--usd-per-aic` rate) AND token/cost per session/day reduced **≥ 30%** vs. historical baseline (or already comfortably `< $60/mo` with zero runaway sessions). | Projected spend `<= $100` but `< 30%` reduction vs. baseline, OR 1–2 runaway/subagent sessions inflated spend despite clean median. | Projected spend **`> $100/mo`** OR higher per-task spend than historical baseline. *(Mark `INCOMPLETE` if cost units are non-USD with no conversion rate, or if Day-1 `assistant_usage_events` coverage was not verified.)* |
| **2. Silent-Bug Catch Signal** | **≥ 2 real silent defects** (leakage, fan-out, test weakening/skip, framing flaw) caught pre-merge/pre-readout across the 4 Medium/High tasks, with **`0` substantive post-audit escapes** AND low false-positive noise. | `1` real catch with `0` escapes, OR catches achieved with moderate false-positive noise that needs skill tightening. | `0` catches AND `>= 1` substantive silent bug escaped to PR/prod, OR cold audits generated mostly style nitpicks. |
| **3. Overhead & Adoption Friction** | Low-stakes tasks skipped ceremony (`0` wasted cold audits); Medium/High overhead **`<= 5 min`** per task; participant rates workflow sustainable for daily use. | Useful catches, but packager/rollover/skill friction exceeded `10 min/task` or hit repo quirks (fixable via tweak). | Participant abandoned steps mid-trial due to friction, or total cycle time slowed meaningfully without quality gain. |
| **4. Guardrail Integrity** | `0` undisclosed test/dbt weakenings; `0` secret/PII/proprietary leaks; `copilot-instructions.md` stayed `< 60` lines (single instructions file verified, no conflicting JetBrains global bloat); individual telemetry kept strictly local. | Minor logging gaps (e.g., missing session IDs) that weaken attribution without safety/privacy breaches. | Credentials/PII/proprietary data leaked or committed, individual telemetry committed to Git, or builder silently softened tests/evals without escalation. |

### Overall Verdict Rule
- **ADOPT (PASS):** Criteria 1 & 4 are `PASS`, and neither Criterion 2 nor 3 is `FAIL`.
- **ITERATE / TWEAK (PARTIAL):** Criterion 4 is `PASS`, and Criteria 1–3 show a clear fixable bottleneck (name the exact 1–2 changes).
- **REJECT / OPTION 0 (FAIL):** Criterion 1 fails (`> $100` pace with no improvement), Criterion 3 shows net slowdown with no catches, or Criterion 4 fails on data safety/privacy.

---

## 5. Voluntary Opt-In, Ethical Compliance & Local-Only Telemetry Charter

This kit is engineered to meet strict corporate security, privacy, and HR/ethical compliance standards:

- **100% Voluntary & Strictly Non-HR-Use:** Participation is voluntary. Trial logs and usage telemetry evaluate **AI workflow tooling effectiveness only**—never individual employee productivity, coding speed, or HR performance.
- **Strictly Local Individual Data (Zero Telemetry in Git):** All individual trial logs, telemetry reports, and verdicts live under `trials/local/` (`.gitignore`d by default). Teammates run `/trial-summary` privately on their own workstations and **NEVER commit** `trials/local/*`, `.trial-kit/out/audit_packet.md`, raw proprietary SQL/Python diffs, raw data, or `.copilot/session-store.db` to Git.
- **Offline Leadership Compilation Only:** If leadership / a Director requests team-wide learnings from the pilot, participants may voluntarily share their sanitized local takeaways directly with leadership to compile offline—never as named employee telemetry in version control and never using AI to rank teammates or flag individual outliers.
- **DLP & Workspace Hygiene:** `ds_context_pack.py` is strictly read-only (no arbitrary command execution, no raw data-file reading) and **fails closed (`exit 3`)** if high-confidence credentials/secrets appear in a diff or embedded skill (refusing to write or clipboard-copy anything). Because `.git/info/exclude` hides overlay files from Git only (not IDE indexing), configure your organization's **GitHub Copilot Content Exclusions** for any sensitive workspace paths.
