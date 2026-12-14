# Quick Playbook: How & When to Use the 5 Slash Prompts

> **Why 1-Shot Stateless Prompts?**  
> Four fresh-chat prompts (`/cold-audit`, `/hostile-check`, `/option-0`, `/trial-summary`) are hard-locked to **`agent: "ask"`, `tools: []`** (1-shot, zero-tool execution). Instead of letting an agent burn 15–25 tool-loop turns crawling files (`$0.50–$3.00`), you feed a pre-packaged, DLP-redacted diff or summary into **1 single request (`$0.01–$0.15`)** — getting ~90% of multi-agent anti-bias benefit at ~5% of the API cost.  
> **Important exception — `/rollover`:** Because `/rollover` runs at the end of a `50k–80k` Agent-mode coding chat, it intentionally **omits** `agent: "ask"` and `tools: []` (and instructs zero tool calls in prose) so changing modes/tool schemas at prefix position 0 does **not** bust your warm KV prompt cache on your largest turn.

---

## 1. Quick-Reference Decision Matrix

| Situation / Trigger | Prompt | Which Chat? | Mode & Model Tier | What to Attach / Paste | Skip When... |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Before coding** a tricky join, model change, or bug fix | **`/option-0`** | Fresh chat *(or Turn 1 before coding)* | `agent: "ask"` (`tools: []`), Frontier *(or budget for medium)* | Observed symptom + target metric + 1–2 file names | Trivial Low-stakes edit with obvious 1-line fix |
| Coding chat hits **`~50k–80k` tokens** or **`12–15` turns** (or finishes a subtask) | **`/rollover`** | **Same tiring coding chat** *(last turn before closing it)* | **Stay in current mode** *(warm KV cache)*, same model | Optional: current `HEAD` SHA + next subtask | Task is already done in `<10` turns |
| **After coding** a Medium/High Python, SQL, or dbt PR (before human review) | **`/cold-audit`** | **Brand-new chat** *(mandatory!)* | `agent: "ask"` (`tools: []`), **Frontier** | `.trial-kit/out/audit_packet.md` (from `ds_context_pack.py`) | Low-stakes cleanup / one-off ad-hoc pull |
| **Before presenting** an EDA insight, causal claim, or exec/Finance ROI readout | **`/hostile-check`** | **Brand-new chat** *(mandatory!)* | `agent: "ask"` (`tools: []`), **Frontier** | Claim + cohort/metric definitions + aggregate stats (**zero raw PII**) | Pure engineering refactor with no business/ROI claim |
| **End of 6-task local trial** (private self-review) | **`/trial-summary`** | **Brand-new chat** *(opened inside this Trial Repo)* | `agent: "ask"` (`tools: []`), **Frontier** | `docs/trial-protocol.md` + `docs/research-foundations.md` + local `trials/local/trial-log.md` & `telemetry_report.md` | Mid-trial (wait until 6 tasks are logged) |

---

## 2. The #1 Rule: Brand-New Chat vs. Same Chat

- **MUST be a brand-new chat (`0` prior turns):** `/cold-audit`, `/hostile-check`, `/trial-summary`.  
  *Why:* Reviewing code or claims inside the same chat that authored them triggers **self-attribution bias** (the model defends its prior choices) and re-bills the entire old conversation context.
- **MUST be the same chat (right before retiring it):** `/rollover`.  
  *Why:* It compresses the active chat's pointers (`<= 15` lines, zero copied metrics) while preserving the warm prompt cache on that final turn so you can close that expensive thread and paste the card into Turn 1 of a fresh chat.
- **Keep Ask Mode ON for audits:** Never switch `/cold-audit` or `/hostile-check` to Agent Mode—the whole point is 1 stateless pass over the compact, DLP-checked packet you already built for `$0`.

---

## 3. Three Everyday DS Walkthroughs

### Scenario A — Medium-Stakes dbt / Python Feature PR
1. *(Optional if design has trade-offs)* Open a fresh chat → run **`/option-0`** with symptom + goal → pick the cleanest approach.
2. Open a normal coding chat on your **budget model** (`gpt-6.1 terra` / `gemini 4 hydrogen`), implement the change, and run `pytest` / `dbt test` in your own terminal.
3. If the chat passes `~12–15` turns or `~50k–80k` tokens mid-task, run **`/rollover`** in that same chat → copy the 15-line pointer card → close the old chat → paste into a fresh chat to finish.
4. Commit your branch cleanly, then run the 0-token read-only DLP packager in your terminal:
   ```powershell
   python ./.trial-kit/ds_context_pack.py --base main --intent "Verbatim business/metric ask" --invariants "grain=1 row per entity_id + as_of_date; preserve dbt not_null/unique" --eval-note "pytest: 14 passed, 0 failed"
   ```
   *(If credentials/secrets appear anywhere in the diff, the packager fails closed with `exit 3` and refuses to write the packet.)*
5. Open a **brand-new chat** → pick your **frontier model** → attach `.trial-kit/out/audit_packet.md` → run **`/cold-audit`**.
6. Fix any `P0`/`P1` findings; if you make a non-trivial follow-up edit, re-pack and re-audit on the new `HEAD` SHA.

### Scenario B — High-Stakes Exec / Finance ROI or Causal Readout
1. Pull aggregate cohort/metric tables locally (**never paste raw PII rows**).
2. Run Scenario A's **`/cold-audit`** on the underlying SQL/Python query code first.
3. Open another **brand-new chat** (frontier model) → paste your headline claim, cohort definitions, and aggregate numbers → run **`/hostile-check`**.
4. Run the 1–3 SQL/Python falsification queries it proposes against your data before putting the slide in front of stakeholders.

### Scenario C — Low-Stakes Ad-Hoc Pull or Small Cleanup
- Skip **all 5 prompts**. Finish in 1 short budget-model thread, sanity-check row counts/tests, and move on. (Log it locally as `Low` in `trials/local/trial-log.md` to verify the stakes gate saved you overhead.)

---

## 4. Common Pitfalls & Quick Fixes

| Pitfall | Fix |
| :--- | :--- |
| **Pasting the coding chat's explanation into `/cold-audit`** | Don't. Attach *only* `audit_packet.md` (which isolates verbatim `## Stakeholder Intent` + raw DLP-redacted diff). |
| **Running `trial_telemetry.py` inside a sandboxed IDE agent** | Run `python ./scripts/trial_telemetry.py ...` directly in your own normal terminal so workspace sandboxes never block reading `%USERPROFILE%\.copilot\session-store.db`. |
| **Forgetting to check which instructions VS Code loaded** | Run `Chat: Open Customizations` once per repo—confirm only `.github/copilot-instructions.md` is active (no duplicate `AGENTS.md` / `CLAUDE.md` double-billing every turn). |
| **Assuming `.git/info/exclude` hides files from Copilot** | It only hides files from Git. Configure **GitHub Copilot Content Exclusions** for any sensitive local workspace paths. |
| **Letting `/cold-audit` nitpick code style** | Already forbidden in `cold-audit.prompt.md`; if noise creeps in anyway, log it in `trials/local/trial-log.md` so `/trial-summary` flags it for tuning. |
