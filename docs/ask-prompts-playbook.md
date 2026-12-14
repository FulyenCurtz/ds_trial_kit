# Quick Playbook: How & When to Use the 5 Ask-Mode Prompts

> **Why Ask-Mode (`agent: "ask"`, `tools: []`)?**  
> Every slash prompt in `.github/prompts/` is locked to **1-shot, zero-tool execution**. Instead of letting an agent burn 15–25 tool-loop turns crawling files (`$0.50–$3.00`), you feed a pre-packaged diff or summary into **1 single request (`$0.01–$0.15`)** — getting ~90% of multi-agent anti-bias benefit at ~5% of the API cost.

---

## 1. Quick-Reference Decision Matrix

| Situation / Trigger | Prompt | Which Chat? | Model Tier | What to Attach / Paste | Skip When... |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Before coding** a tricky join, model change, or bug fix | **`/option-0`** | Fresh chat *(or Turn 1 before coding)* | Frontier *(or budget for medium)* | Observed symptom + target metric + 1–2 file names | Trivial Low-stakes edit with obvious 1-line fix |
| Coding chat hits **`~50k–80k` tokens** or **`12–15` turns** (or finishes a subtask) | **`/rollover`** | **Same tiring coding chat** *(last turn before closing it)* | Same model already selected | Optional: current `HEAD` SHA + next subtask | Task is already done in `<10` turns |
| **After coding** a Medium/High Python, SQL, or dbt PR (before human review) | **`/cold-audit`** | **Brand-new chat** *(mandatory!)* | **Frontier** | `.trial-kit/out/audit_packet.md` (from `ds_context_pack.py`) | Low-stakes cleanup / one-off ad-hoc pull |
| **Before presenting** an EDA insight, causal claim, or exec/Finance ROI readout | **`/hostile-check`** | **Brand-new chat** *(mandatory!)* | **Frontier** | Claim + cohort/metric definitions + aggregate stats (**zero raw PII**) | Pure engineering refactor with no business/ROI claim |
| **End of 6-task trial** (single teammate OR multi-teammate team rollup) | **`/trial-summary`** | **Brand-new chat** *(opened inside this Trial Repo)* | **Frontier** | `docs/trial-protocol.md` + `docs/research-foundations.md` + `trials/<handle>/trial-log.md` & `telemetry_report.md` | Mid-trial (wait until 6 tasks are logged) |

---

## 2. The #1 Rule: Brand-New Chat vs. Same Chat

- **MUST be a brand-new chat (`0` prior turns):** `/cold-audit`, `/hostile-check`, `/trial-summary`.  
  *Why:* Reviewing code or claims inside the same chat that authored them triggers **self-attribution bias** (the model defends its prior choices) and re-bills the entire old conversation context.
- **MUST be the same chat (right before retiring it):** `/rollover`.  
  *Why:* It compresses the active chat's pointers (`<= 15` lines, zero copied metrics) so you can close that expensive thread and paste the card into Turn 1 of a fresh chat.
- **Keep Ask Mode ON:** Never switch `/cold-audit` or `/hostile-check` back to Agent Mode—the whole point is 1 stateless pass over the compact packet you already built for `$0`.

---

## 3. Three Everyday DS Walkthroughs

### Scenario A — Medium-Stakes dbt / Python Feature PR
1. *(Optional if design has trade-offs)* Open Ask mode → run **`/option-0`** with symptom + goal → pick the cleanest approach.
2. Open a normal coding chat on your **budget model** (`gpt-6.1 terra` / `gemini 4 hydrogen`) and implement + run `pytest` / `dbt test` (redirecting long output to `.trial-kit/out/`).
3. If the chat passes `~12–15` turns or `~50k–80k` tokens mid-task, run **`/rollover`** → copy the 15-line pointer card → close the old chat → paste into a fresh chat to finish.
4. Commit your branch cleanly, then run the 0-token packager in your terminal:
   ```powershell
   python .\.trial-kit\ds_context_pack.py `
     --base main `
     --intent "Verbatim business/metric ask" `
     --invariants "grain=1 row per entity_id + as_of_date; preserve dbt not_null/unique" `
     --cmd "pytest -q"
   ```
5. Open a **brand-new chat** → pick your **frontier model** → attach `.trial-kit/out/audit_packet.md` → run **`/cold-audit`**.
6. Fix any `P0`/`P1` findings; if you make a non-trivial follow-up edit, re-pack and re-audit on the new `HEAD` SHA.

### Scenario B — High-Stakes Exec / Finance ROI or Causal Readout
1. Pull aggregate cohort/metric tables locally (**never paste raw PII rows**).
2. Run Scenario A's **`/cold-audit`** on the underlying SQL/Python query code first.
3. Open another **brand-new chat** (frontier model) → paste your headline claim, cohort definitions, and aggregate numbers → run **`/hostile-check`**.
4. Run the 1–3 SQL/Python falsification queries it proposes against your data before putting the slide in front of stakeholders.

### Scenario C — Low-Stakes Ad-Hoc Pull or Small Cleanup
- Skip **all 5 prompts**. Finish in 1 short budget-model thread, sanity-check row counts/tests, and move on. (Log it as `Low` in `trial-log.md` to verify the stakes gate saved you overhead.)

---

## 4. Common Pitfalls & Quick Fixes

| Pitfall | Fix |
| :--- | :--- |
| **Pasting the coding chat's explanation into `/cold-audit`** | Don't. Attach *only* `audit_packet.md` (which isolates verbatim `## Stakeholder Intent` + raw diff). |
| **Running `trial_telemetry.py` inside a sandboxed IDE agent** | Run `python .\scripts\trial_telemetry.py ...` directly in your own PowerShell terminal so workspace sandboxes never block reading `%USERPROFILE%\.copilot\session-store.db`. |
| **Forgetting to check which instructions VS Code loaded** | Run `Chat: Open Customizations` once per repo—confirm only `.github/copilot-instructions.md` is active (no duplicate `AGENTS.md` double-billing every turn). |
| **Letting `/cold-audit` nitpick code style** | Already forbidden in `cold-audit.prompt.md`; if noise creeps in anyway, log it in `trial-log.md` so `/trial-summary` flags it for tuning. |
