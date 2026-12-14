# DS AI Workflow Trial Kit (API-Budget Edition)

A standalone, team-agnostic starter kit for testing **high-ROI, low-token AI engineering & Data Science workflows** in **VS Code + GitHub Copilot** (Python + SQL / dbt repositories) under a hard monthly API/credit cap (default: **$100/month per person**).

Licensed under **[`MIT-0` (MIT No Attribution)](LICENSE)** — zero PowerShell scripts, zero third-party Python dependencies, fail-closed DLP redaction on diffs, and strictly local-only individual telemetry.

## Why This Repo Exists

Naive multi-agent setups burn through API budgets quickly—even on budget models—because every agentic tool loop re-sends growing context quadratically (`O(T²)`), spawned subagents miss prompt caches and repeat repo discovery, and verbose logs/outputs multiply spend. At the same time, single-thread DS workflows fail silently (temporal leakage, join fan-out, dbt/pytest test weakening, confounded ROI claims).

This kit tests whether combining **0-token read-only local diff packaging** + **bounded single-thread coding** + **1-shot stateless Ask-mode audits (tools off)** + **private local SQLite usage telemetry** cuts per-task API spend while catching real silent bugs pre-merge.

> Full evidence base: [docs/research-foundations.md](docs/research-foundations.md)  
> Formal Pass/Partial/Fail rubric & Ethical Charter: [docs/trial-protocol.md](docs/trial-protocol.md)  
> Quick prompt usage guide: [docs/ask-prompts-playbook.md](docs/ask-prompts-playbook.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `LICENSE` | OSI-approved `MIT-0` (MIT No Attribution) license for clean corporate intake. |
| `.github/copilot-instructions.md` | Strictly `<60`-line single-source instruction file (no duplicate `AGENTS.md`). |
| `.github/prompts/*.prompt.md` | 5 VS Code slash prompts: 4 fresh-chat Ask-mode prompts (`agent: "ask"`, `tools: []`) — `/cold-audit`, `/hostile-check`, `/option-0`, `/trial-summary` — plus cache-preserving `/rollover`. |
| `docs/research-foundations.md` | Self-contained research synthesis explaining *why* each habit exists (for teammates & work AI agents). |
| `docs/trial-protocol.md` | Experimental protocol, Barbell model-routing guide, Ethical & Local-Only Telemetry Charter, and objective rubric. |
| `docs/ask-prompts-playbook.md` | 1-page decision matrix and walkthroughs for when and how to run all 5 slash prompts. |
| `scripts/trial_setup.py` | Pure-stdlib Python 3 CLI replacing PowerShell setup: installs/verifies/uninstalls target-repo overlays via UTF-8 no-BOM `.git/info/exclude` and scaffolds local-only `trials/local/`. |
| `scripts/ds_context_pack.py` | Zero-token, read-only, diff-only Python CLI packaging `HEAD` SHA, allowlisted Python/SQL/dbt diffs, bidirectional test-tamper watch, and fail-closed secret/PII redaction (`<4k` tokens). |
| `scripts/trial_telemetry.py` | Zero-temp-copy, in-memory `?mode=ro` SQLite analyzer for local `.copilot/session-store.db` (`assistant_usage_events`) comparing historical baseline vs. trial spend privately on your machine. |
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
- Creates `trials/local/trial-log.md` (**strictly `.gitignore`d** — individual logs and telemetry stay local on your workstation and are never committed to shared Git).

### 2. Run the Day-1 Telemetry Coverage Check (Read-Only, 0 Temp Files, 0 Tokens)
Run this directly in your own terminal (defaults to `%USERPROFILE%\.copilot\session-store.db`; pass `--db <path>` only if stored elsewhere):
```powershell
python ./scripts/trial_telemetry.py inspect
```
- **Mandatory Day-1 check:** Note the row count, run **1 short VS Code Ask-mode turn**, then re-run `inspect` to verify whether Ask-mode calls increment `assistant_usage_events` and confirm the cost column units (`USD` vs. `credits`/`multiplier`). If VS Code Chat logs elsewhere in your environment, use the `Manual Spend (Fallback)` column in `trials/local/trial-log.md`.

### 3. Install the Lightweight Overlay Into Your Target Work DS Repo
```powershell
python ./scripts/trial_setup.py install --target-repo "<path-to-your-work-ds-repo>" --verify
```
- Adds overlay paths strictly to the target repo's `.git/info/exclude` (UTF-8 without BOM; company `.gitignore` and PR diffs stay 100% clean).
- Refuses loudly (`exit 2`) if any overlay path is already tracked by Git.
- Never installs `/trial-summary` into company DS repos (only the 4 daily prompts + `copilot-instructions.md` + `.trial-kit/`).
- In VS Code (inside your work DS repo), run **`Chat: Open Customizations`** and verify only **one** workspace instructions file is loaded, then fill the 4-line repo stub at the bottom of `.github/copilot-instructions.md`.
- **Manual 5-Line Fallback (zero setup scripts):** Copy `.github/copilot-instructions.md`, the 4 daily prompts (`cold-audit`, `hostile-check`, `option-0`, `rollover`), `scripts/ds_context_pack.py` → `.trial-kit/`, and `templates/NEGATIVE_KNOWLEDGE.md` → `.trial-kit/`, then append these 6 lines to `<work-repo>/.git/info/exclude`:
  ```text
  .github/copilot-instructions.md
  .github/prompts/cold-audit.prompt.md
  .github/prompts/hostile-check.prompt.md
  .github/prompts/option-0.prompt.md
  .github/prompts/rollover.prompt.md
  .trial-kit/
  ```

### 4. Run 6 Real Tasks (4 Medium/High + 2 Low-Stakes)
- **Low stakes** (one-off query/plot/cleanup): 1 short thread on your budget model (`<= 15`-line replies). Skip cold audits.
- **Medium/High stakes** (feature pipeline, complex SQL/dbt model, PR, exec/ROI claim):
  1. *(Optional before complex changes)* Run `/option-0` in a fresh Ask-mode chat before coding.
  2. Code in 1 lean thread on your budget model (`~50k–80k` token / `12–15` turn rollover via `/rollover` in the same chat; `3×`-repeat hard stop).
  3. Pack a 0-token, read-only, DLP-checked diff packet from your target work repo (run `pytest` / `dbt test` separately in your own shell and pass a short sanitized `--eval-note` if desired):
     ```powershell
     python ./.trial-kit/ds_context_pack.py --base main --intent "Verbatim business/metric requirement" --invariants "grain=1 row per entity_id + as_of_date; no post-event cols" --eval-note "pytest: 14 passed, 0 failed"
     ```
     *(Fails closed with `exit 3` if a high-confidence credential/secret pattern appears in the diff; automatically redacts emails, SSNs, Luhn-valid cards, and user-home paths.)*
  4. Open a **brand-new Copilot Chat** (Ask mode, frontier model), attach `.trial-kit/out/audit_packet.md`, and run **`/cold-audit`** (plus **`/hostile-check`** for High-stakes ROI/causal claims).
  5. Log the task row locally in `trials/local/trial-log.md`.

### 5. Run Your Private End-of-Trial Evaluation (Stays Local)
```powershell
python ./scripts/trial_telemetry.py report --trial-start YYYY-MM-DD --budget 100 --out "./trials/local/telemetry_report.md"
```
Then open this Trial Repo in VS Code, start a **brand-new Copilot Chat (Ask mode)**, attach `docs/trial-protocol.md`, `docs/research-foundations.md`, `trials/local/trial-log.md`, and `trials/local/telemetry_report.md`, and run **`/trial-summary`**. Save your verdict locally to `trials/local/trial-verdict.md` (**do not commit**). If leadership requests team-wide learnings, you may voluntarily share your sanitized summary directly with your Director/lead to compile offline.

To cleanly remove the overlay from a work repo later (preserving `NEGATIVE_KNOWLEDGE.md` and keeping `git status` clean):
```powershell
python ./scripts/trial_setup.py uninstall --target-repo "<path-to-your-work-ds-repo>"
```
Pass `--purge-notes` to also delete `.trial-kit/` and remove the `.git/info/exclude` entry completely.
