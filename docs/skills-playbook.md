# Quick Playbook: How & When to Use the 5 Agent Skills (PyCharm + VS Code)

> **Why Agent Skills (`.github/skills/<name>/SKILL.md`)?**  
> Legacy `.github/prompts/*.prompt.md` files are deprecated and unreliable across IDEs. Agent Skills under `.github/skills/<name>/SKILL.md` with `disable-model-invocation: true` work cleanly as explicit `/` slash commands in **both PyCharm Copilot (primary)** and **VS Code Copilot (secondary)** — even when hidden in `.git/info/exclude`.  
> **Mode Discipline Matters:** Because `SKILL.md` does not auto-switch chat modes, every skill opens with a **bold no-tool guardrail**, and you pick the mode manually:
> - **Fresh Ask Mode** for `/cold-audit`, `/hostile-check`, `/option-0`, and `/trial-summary` (1 single request `~$0.01–$0.15` vs. `$0.50–$3.00` for multi-turn reviewer loops). In **PyCharm**, also toggle **active-file auto-context OFF** before `/cold-audit` or `/hostile-check` so open editor tabs never leak unrelated code into a cold review.
> - **Stay in Current Mode** for `/rollover` at the end of a `50k–80k` coding thread so changing modes/tool schemas at prefix position 0 does **not** bust your warm KV prompt cache on your largest turn.

---

## 1. Quick-Reference Decision Matrix

| Situation / Trigger | Skill | Which Chat? | Mode & Model Tier | What to Attach / Paste | Skip When... |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Before coding** a tricky join, model change, or bug fix | **`/option-0`** | Fresh chat *(or Turn 1 before coding)* | Manual **Ask** mode, Frontier *(or budget for medium)* | Observed symptom + target metric + 1–2 file names | Trivial Low-stakes edit with obvious 1-line fix |
| Coding chat hits **`~50k–80k` tokens** or **`12–15` turns** (or finishes a subtask) | **`/rollover`** | **Same tiring coding chat** *(last turn before closing it)* | **Stay in current mode** *(warm KV cache)*, same model | Optional: current `HEAD` SHA + next subtask | Task is already done in `<10` turns |
| **After coding** a Medium/High Python, SQL, or dbt PR (before human review) | **`/cold-audit`** | **Brand-new chat** *(mandatory!)* | Manual **Ask** mode (PyCharm: **active-file auto-context OFF**), **Frontier** | `.trial-kit/out/audit_packet.md` (or 1-paste via `--with-skill cold-audit --copy`) | Low-stakes cleanup / one-off ad-hoc pull |
| **Before presenting** an EDA insight, causal claim, or exec/Finance ROI readout | **`/hostile-check`** | **Brand-new chat** *(mandatory!)* | Manual **Ask** mode (PyCharm: **active-file auto-context OFF**), **Frontier** | Claim + cohort/metric definitions + aggregate stats (**zero raw PII**) | Pure engineering refactor with no business/ROI claim |
| **End of 6-task local trial** (private self-review) | **`/trial-summary`** | **Brand-new chat** *(opened inside this Trial Repo)* | Manual **Ask** mode, **Frontier** | `docs/trial-protocol.md` + `docs/research-foundations.md` + local `trials/local/trial-log.md` & `telemetry_report.md` | Mid-trial (wait until 6 tasks are logged) |

---

## 2. The #1 Rule: Brand-New Chat vs. Same Chat

- **MUST be a brand-new chat (`0` prior turns) in Ask mode:** `/cold-audit`, `/hostile-check`, `/trial-summary`.  
  *Why:* Reviewing code or claims inside the same chat that authored them triggers **self-attribution bias** (the model defends its prior choices) and re-bills the entire old conversation context.
- **PyCharm Active-File Auto-Context OFF (for `/cold-audit` & `/hostile-check`):** PyCharm Copilot often auto-attaches your currently focused editor tab. Toggle active-file context OFF in the chat input bar before running cold audits so the reviewer sees **only** your curated, DLP-checked packet or aggregate summary.
- **MUST be the same chat & same mode (right before retiring it):** `/rollover`.  
  *Why:* It compresses the active chat's pointers (`<= 15` lines, zero copied metrics) while preserving the warm prompt cache on that final turn so you can close that expensive thread and paste the card into Turn 1 of a fresh chat.
- **1-Paste Fallback When `#file` Search Hides Excluded Files:** Because `.trial-kit/` is excluded in `.git/info/exclude`, some IDE `#file` pickers hide `.trial-kit/out/audit_packet.md`. Pass `--with-skill cold-audit --copy` to `ds_context_pack.py` to prepend the skill instructions (sans YAML frontmatter) and copy the full packet to your clipboard — then just paste (`Ctrl+V`) into a brand-new Ask-mode chat.

---

## 3. Three Everyday DS Walkthroughs

### Scenario A — Medium-Stakes dbt / Python Feature PR
1. **One-time repo prerequisite:** Confirm you already installed the overlay into this work repo:
   ```powershell
   python <path-to-trial-kit>/scripts/trial_setup.py install --target-repo "<path-to-work-ds-repo>" --verify
   ```
2. *(Optional if design has trade-offs)* Open a fresh chat → select **Ask** mode → run **`/option-0`** with symptom + goal → pick the cleanest approach.
3. Open a normal coding chat on your **budget model** (`gpt-6.1 terra` / `gemini 4 hydrogen`), implement the change, and run `pytest` / `dbt test` in your own terminal.
4. If the chat passes `~12–15` turns or `~50k–80k` tokens mid-task, run **`/rollover`** in that **same chat and same mode** → copy the 15-line pointer card → close the old chat → paste into a fresh chat to finish.
5. Commit your branch cleanly, then run the 0-token read-only DLP packager in your terminal:
   ```powershell
   python ./.trial-kit/ds_context_pack.py --base main --intent "Verbatim business/metric ask" --invariants "grain=1 row per entity_id + as_of_date; preserve dbt not_null/unique" --eval-note "pytest: 14 passed, 0 failed"
   ```
   *(If `#file` hides `.trial-kit/out/audit_packet.md`, add `--with-skill cold-audit --copy` for a single `Ctrl+V` paste. If credentials/secrets appear anywhere in the diff, the packager fails closed with `exit 3` and refuses to write or copy the packet.)*
6. Open a **brand-new chat** → manually select **Ask** mode + your **frontier model** → in PyCharm toggle **active-file auto-context OFF** → attach `.trial-kit/out/audit_packet.md` and run **`/cold-audit`** (or paste directly if you used `--with-skill cold-audit --copy`).
7. Fix any `P0`/`P1` findings; if you make a non-trivial follow-up edit, re-pack and re-audit on the new `HEAD` SHA.

### Scenario B — High-Stakes Exec / Finance ROI or Causal Readout
1. Pull aggregate cohort/metric tables locally (**never paste raw PII rows**).
2. Run Scenario A's **`/cold-audit`** on the underlying SQL/Python query code first.
3. Open another **brand-new chat** → manually select **Ask** mode + your **frontier model** → in PyCharm toggle **active-file auto-context OFF** → paste your headline claim, cohort definitions, and aggregate numbers → run **`/hostile-check`**.
4. Run the 1–3 SQL/Python falsification queries it proposes against your data before putting the slide in front of stakeholders.

### Scenario C — Low-Stakes Ad-Hoc Pull or Small Cleanup
- Skip **all 5 skills**. Finish in 1 short budget-model thread, sanity-check row counts/tests, and move on. (Log it locally as `Low` in `trials/local/trial-log.md` to verify the stakes gate saved you overhead.)

---

## 4. Common Pitfalls & Quick Fixes (PyCharm + VS Code)

| Pitfall | Fix |
| :--- | :--- |
| **Slash skills don't appear right after `trial_setup.py install`** | Reload/reopen Copilot Chat in **PyCharm** (or reload window in **VS Code**) so the IDE rescans `.github/skills/<name>/SKILL.md`. |
| **`#file` picker hides `.trial-kit/out/audit_packet.md`** | Because `.trial-kit/` is in `.git/info/exclude`, run `ds_context_pack.py ... --with-skill cold-audit --copy` and paste (`Ctrl+V`) directly into a fresh Ask-mode chat. |
| **PyCharm leaks an open file into `/cold-audit` or `/hostile-check`** | Toggle **active-file auto-context OFF** in the PyCharm Copilot Chat input bar before sending your fresh Ask-mode audit turn. |
| **Double-billed system instructions across workspace + global configs** | Run `trial_setup.py verify --target-repo <repo>`. In **PyCharm**, check `Settings -> Tools -> GitHub Copilot` and verify no large `%LOCALAPPDATA%\github-copilot\intellij\global-copilot-instructions.md` (`~/.config/...` on macOS/Linux) stacks on top. In **VS Code**, run `Ctrl+Shift+P -> Chat: Open Customizations -> Instructions` and confirm only `.github/copilot-instructions.md` is active. |
| **Running `trial_telemetry.py` for VS Code Copilot Chat** | Automated SQLite telemetry (`%USERPROFILE%\.copilot\session-store.db`) is populated by **PyCharm Copilot & Copilot CLI (primary)** — not standard VS Code Chat. VS Code users track spend via their corporate Copilot billing portal + `Manual Spend (Fallback)` in `trials/local/trial-log.md`. |
| **Running `trial_telemetry.py` inside a sandboxed IDE agent** | Run `python ./scripts/trial_telemetry.py ...` directly in your own normal terminal so workspace sandboxes never block reading `%USERPROFILE%\.copilot\session-store.db`. |
| **Assuming `.git/info/exclude` hides files from Copilot** | It only hides files from Git. Configure **GitHub Copilot Content Exclusions** for any sensitive local workspace paths. |
| **Letting `/cold-audit` nitpick code style** | Already forbidden in `.github/skills/cold-audit/SKILL.md`; if noise creeps in anyway, log it in `trials/local/trial-log.md` so `/trial-summary` flags it for tuning. |
