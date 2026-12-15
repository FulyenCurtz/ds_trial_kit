# DS AI Workflow Trial Kit (API-Budget Edition)

A standalone, team-agnostic starter kit for testing **high-ROI, low-token AI engineering & Data Science workflows** in **PyCharm + GitHub Copilot / Copilot CLI (primary)** and **VS Code + GitHub Copilot (secondary)** across Python + SQL / dbt repositories under a hard monthly API/credit cap (default: **$100/month per person**).

Licensed under **[`MIT-0` (MIT No Attribution)](LICENSE)** — zero PowerShell scripts, zero third-party Python dependencies, fail-closed DLP redaction on diffs, cross-IDE Agent Skills (`.github/skills/<name>/SKILL.md`), and strictly local-only individual telemetry.

## Why This Repo Exists

Naive multi-agent setups burn through API budgets quickly—even on budget models—because every agentic tool loop re-sends growing context quadratically (`O(T²)`), spawned subagents miss prompt caches and repeat repo discovery, and verbose logs/outputs multiply spend. At the same time, single-thread DS workflows fail silently (temporal leakage, join fan-out, dbt/pytest test weakening, confounded ROI claims).

This kit tests whether combining **0-token read-only local diff packaging** + **bounded single-thread coding** + **1-shot stateless Ask-mode Agent Skills (no tools)** + **private local SQLite usage telemetry** cuts per-task API spend while catching real silent bugs pre-merge.

> Full evidence base: [docs/research-foundations.md](docs/research-foundations.md)  
> Formal Pass/Partial/Fail rubric & Ethical Charter: [docs/trial-protocol.md](docs/trial-protocol.md)  
> Quick skills usage guide (PyCharm + VS Code): [docs/skills-playbook.md](docs/skills-playbook.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `LICENSE` | OSI-approved `MIT-0` (MIT No Attribution) license for clean corporate intake. |
| `.github/copilot-instructions.md` | Strictly `<60`-line single-source instruction file (no duplicate `AGENTS.md`). |
| `.github/skills/<name>/SKILL.md` | 5 manual Agent Skills (`disable-model-invocation: true`, works in both PyCharm and VS Code even under `.git/info/exclude`): `/cold-audit`, `/hostile-check`, `/option-0`, `/rollover`, plus Trial-Repo-only `/trial-summary`. |
| `docs/research-foundations.md` | Self-contained research synthesis explaining *why* each habit exists (for teammates & work AI agents). |
| `docs/trial-protocol.md` | Experimental protocol, Barbell model-routing guide, PyCharm/CLI vs. VS Code telemetry split, Ethical Charter, and objective rubric. |
| `docs/skills-playbook.md` | 1-page decision matrix and PyCharm + VS Code walkthroughs for all 5 slash skills. |
| `scripts/trial_setup.py` | Pure-stdlib Python 3 CLI: installs/verifies/uninstalls target-repo overlays via UTF-8 no-BOM `.git/info/exclude`, preserves pre-existing `.github/skills/`, warns on JetBrains global instructions, and scaffolds local-only `trials/local/`. |
| `scripts/ds_context_pack.py` | Zero-token, read-only, diff-only Python CLI packaging `HEAD` SHA, allowlisted Python/SQL/dbt diffs, bidirectional test-tamper watch, fail-closed secret/PII redaction (`<4k` tokens), plus optional `--with-skill <name>` and `--copy` 1-paste fallback. |
| `scripts/trial_telemetry.py` | Zero-temp-copy, in-memory `?mode=ro` SQLite analyzer for PyCharm Copilot & Copilot CLI (`%USERPROFILE%\.copilot\session-store.db` -> `assistant_usage_events`), converting `total_nano_aiu` to AIC + Est. USD (`--usd-per-aic 0.01`) and reporting `reasoning_tokens`, `turn_index`, `request_multiplier`, and subagent spend share. |
| `templates/` | Starter `NEGATIVE_KNOWLEDGE.md` and strictly local-only `trial-log.md`. |
| `trials/` | Local-only trial directory (`trials/*` is `.gitignore`d except `README.md` and `_example/`). |

---

## Clean Corporate Intake (History-Free Import)

Before hosting this kit inside an internal corporate GitHub organization:
1. Follow your organization's standard external-code / security intake review (all scripts are pure Python 3 stdlib, readable in full, and licensed `MIT-0`).
2. **Import cleanly without external commit history** — export only the working files (never push external personal Git commit history into corporate GitHub):
   ```powershell
   # Export a clean, history-free directory from an approved local checkout/archive
   # (Uses --output file instead of piping so Windows PowerShell 5.1 never corrupts binary streams)
   git -C "<source-copy>" archive --format=zip --output kit-export.zip HEAD
   New-Item -ItemType Directory -Path ds-ai-workflow-trial -Force | Out-Null
   tar -xf kit-export.zip -C ds-ai-workflow-trial
   Remove-Item kit-export.zip
   cd ds-ai-workflow-trial
   git init -b main
   git add .
   git commit -m "Initial DS AI workflow trial kit"
   git remote add origin <your-corporate-github-repo-url>
   git push -u origin main
   ```
3. Confirm your corporate Copilot tenant's DLP / zero-data-retention policy and configure **Copilot Content Exclusions** for any sensitive workspace paths (note: `.git/info/exclude` hides files from Git only, not IDE indexing).

---

## 5-Minute Day-1 Quickstart (For Any Teammate)

### 1. Clone Your Team's Internal Trial Repo & Initialize Your Private Local Log
```powershell
git clone <your-corporate-trial-repo-url> ds-ai-workflow-trial
cd ds-ai-workflow-trial
python ./scripts/trial_setup.py init-local
```
- Creates `trials/local/trial-log.md` (**strictly `.gitignore`d** — individual logs and telemetry stay local on your workstation and are never committed to shared Git). Fill in the `IDE (PyCharm / Copilot CLI / VS Code)` metadata line.

### 2. Run the Day-1 Telemetry Coverage Check (Read-Only, 0 Temp Files, 0 Tokens)
Run this directly in your own terminal (defaults to `%USERPROFILE%\.copilot\session-store.db`; pass `--db <path>` only if stored elsewhere):
```powershell
python ./scripts/trial_telemetry.py inspect
```
- **Primary (PyCharm Copilot & Copilot CLI):** Both automatically populate `%USERPROFILE%\.copilot\session-store.db` → `assistant_usage_events` (`total_nano_aiu`, `request_multiplier`, `cache_read_tokens`, `reasoning_tokens`, `turn_index`, `agent_id`/`parent_tool_call_id`). Note the row count, run **1 short PyCharm/CLI Ask-mode turn**, then re-run `inspect` to confirm row count increments by `+1` and verify your billing rate (`--usd-per-aic`, default `0.01`, where `1e9 nano_aiu = 1 AIC ≈ $0.01`).
- **Secondary (VS Code Copilot Chat):** Standard VS Code Copilot Chat does **not** populate `assistant_usage_events` (and built-in debug views vary or error across corporate builds). VS Code users still run `inspect` once on Day 1 to confirm, then track rollover by turn count (`12–15` turns) and log observed spend from their corporate Copilot billing portal in the `Manual Spend (Fallback)` column of `trials/local/trial-log.md`.

### 3. Install the Lightweight Overlay Into Your Target Work DS Repo *(Prerequisite Before `ds_context_pack.py`)*
Run this **once per target work DS repo** before running `.trial-kit/ds_context_pack.py`:
```powershell
python ./scripts/trial_setup.py install --target-repo "<path-to-your-work-ds-repo>" --verify
```
- Installs `.github/copilot-instructions.md`, the 4 daily Agent Skills under `.github/skills/<name>/SKILL.md` (`cold-audit`, `hostile-check`, `option-0`, `rollover`), and `.trial-kit/` (`ds_context_pack.py` + `NEGATIVE_KNOWLEDGE.md`). Never installs `/trial-summary` into company DS repos.
- Adds ONLY kit-owned paths to the target repo's `.git/info/exclude` (UTF-8 without BOM; company `.gitignore`, PR diffs, and any pre-existing `.github/skills/` stay 100% untouched). Refuses loudly (`exit 2`) if any kit path is already tracked by Git.
- Warns if extra workspace instructions (`AGENTS.md`, `CLAUDE.md`) or JetBrains global Copilot instructions (`%LOCALAPPDATA%\github-copilot\intellij\global-copilot-instructions.md` / `~/.config/github-copilot/intellij/global-copilot-instructions.md`) exist and could double-bill system tokens.
- **IDE verification after install (reload Chat / Window so newly added skills appear):**
  - **PyCharm (Primary):** `Settings -> Tools -> GitHub Copilot` — verify custom instructions & Agent Skills are active; check that no bloated global JetBrains instructions are stacking on top.
  - **VS Code (Secondary):** `Ctrl+Shift+P -> Chat: Open Customizations -> Instructions` — verify only **one** workspace instructions file is loaded, and confirm the 4 skills appear under Skills.
- Fill the 4-line repo stub at the bottom of `.github/copilot-instructions.md`.
- **Manual Fallback (zero setup scripts):** Copy `.github/copilot-instructions.md`, the 4 daily skill folders under `.github/skills/{cold-audit,hostile-check,option-0,rollover}/SKILL.md`, `scripts/ds_context_pack.py` → `.trial-kit/`, and `templates/NEGATIVE_KNOWLEDGE.md` → `.trial-kit/`, then append these 6 lines to `<work-repo>/.git/info/exclude`:
  ```text
  .github/copilot-instructions.md
  .github/skills/cold-audit/
  .github/skills/hostile-check/
  .github/skills/option-0/
  .github/skills/rollover/
  .trial-kit/
  ```

### 4. Run 6 Real Tasks (4 Medium/High + 2 Low-Stakes)
- **Low stakes** (one-off query/plot/cleanup): 1 short thread on your budget model (`<= 15`-line replies). Skip cold audits.
- **Medium/High stakes** (feature pipeline, complex SQL/dbt model, PR, exec/ROI claim):
  1. *(Optional before complex changes)* Open a fresh chat, manually select **Ask** mode, and run **`/option-0`** before coding.
  2. Code in 1 lean thread on your budget model (`~50k–80k` token / `12–15` turn rollover via **`/rollover`** **staying in your current chat and current mode** so KV cache stays warm; `3×`-repeat hard stop).
  3. Pack a 0-token, read-only, DLP-checked diff packet from inside your target work repo *(prerequisite: Step 3 `trial_setup.py install` has installed `.trial-kit/ds_context_pack.py`; run `pytest` / `dbt test` separately in your own shell)*:
     ```powershell
     python ./.trial-kit/ds_context_pack.py --base main --intent "Verbatim business/metric requirement" --invariants "grain=1 row per entity_id + as_of_date; no post-event cols" --eval-note "pytest: 14 passed, 0 failed"
     ```
     *(Fails closed with `exit 3` if a high-confidence credential/secret pattern appears in the diff; automatically redacts emails, SSNs, Luhn-valid cards, and user-home paths.)*
     **1-Paste Fallback (when `#file` search hides git-excluded `.trial-kit/out/audit_packet.md`):** Add `--with-skill cold-audit --copy` to prepend the `cold-audit` skill body (sans YAML frontmatter) and copy the finished DLP-approved packet directly to your clipboard:
     ```powershell
     python ./.trial-kit/ds_context_pack.py --base main --intent "Verbatim business/metric requirement" --invariants "grain=1 row per entity_id + as_of_date" --with-skill cold-audit --copy
     ```
  4. Open a **brand-new Copilot Chat**, manually select **Ask** mode + your **frontier model** (in **PyCharm**, toggle **active-file auto-context OFF** first so only the packet is reviewed), attach `.trial-kit/out/audit_packet.md` and run **`/cold-audit`** — or simply paste (`Ctrl+V`) if you used `--with-skill cold-audit --copy`. For High-stakes ROI/causal claims, open a second fresh Ask-mode chat (active-file auto-context OFF) and run **`/hostile-check`**.
  5. Log the task row locally in `trials/local/trial-log.md`.

### 5. Run Your Private End-of-Trial Evaluation (Stays Local)
```powershell
python ./scripts/trial_telemetry.py report --trial-start YYYY-MM-DD --budget 100 --usd-per-aic 0.01 --out "./trials/local/telemetry_report.md"
```
Then open this Trial Repo in **PyCharm** (primary) or **VS Code** (secondary), start a **brand-new Copilot Chat** manually set to **Ask** mode, attach `docs/trial-protocol.md`, `docs/research-foundations.md`, `trials/local/trial-log.md`, and `trials/local/telemetry_report.md`, and run **`/trial-summary`**. Save your verdict locally to `trials/local/trial-verdict.md` (**do not commit**). If leadership requests team-wide learnings, you may voluntarily share your sanitized summary directly with your Director/lead to compile offline.

To cleanly remove the overlay from a work repo later (preserving `NEGATIVE_KNOWLEDGE.md`, preserving any pre-existing `.github/skills/`, and keeping `git status` clean):
```powershell
python ./scripts/trial_setup.py uninstall --target-repo "<path-to-your-work-ds-repo>"
```
Pass `--purge-notes` to also delete `.trial-kit/` and remove the `.git/info/exclude` entry completely.
