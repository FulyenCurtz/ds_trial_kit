# DS AI Workflow Trial Kit (API-Budget Edition)

A standalone, team-agnostic starter kit and experiment log for testing **high-ROI, low-token AI engineering & Data Science workflows** in **VS Code + GitHub Copilot** (Python + SQL / dbt repositories) under a hard monthly API/credit cap (default: **\$100/month per person**).

## Why This Repo Exists

Naive multi-agent setups burn through API budgets quickly—even on budget models—because every agentic tool loop re-sends growing context quadratically (`O(T²)`), spawned subagents miss prompt caches and repeat repo discovery, and verbose logs/outputs multiply spend. At the same time, single-thread DS workflows fail silently (temporal leakage, join fan-out, dbt/pytest test weakening, confounded ROI claims).

This kit tests whether combining **0-token deterministic local scripts** + **bounded single-thread coding** + **1-shot stateless Ask-mode audits (tools off)** + **local SQLite usage telemetry** cuts per-task API spend while catching real silent bugs pre-merge.

> Full evidence base: [docs/research-foundations.md](docs/research-foundations.md)  
> Formal Pass/Partial/Fail rubric: [docs/trial-protocol.md](docs/trial-protocol.md)  
> Quick prompt usage guide: [docs/ask-prompts-playbook.md](docs/ask-prompts-playbook.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `.github/copilot-instructions.md` | Strictly `<60`-line single-source instruction file (no duplicate `AGENTS.md`). |
| `.github/prompts/*.prompt.md` | 5 one-click VS Code slash prompts locked to `agent: "ask"` (tools off): `/cold-audit`, `/hostile-check`, `/option-0`, `/rollover`, `/trial-summary`. |
| `docs/research-foundations.md` | Self-contained research synthesis explaining *why* each habit exists (for teammates & work AI agents). |
| `docs/trial-protocol.md` | Experimental protocol, Barbell model-routing guide, privacy rules, and objective success rubric. |
| `docs/ask-prompts-playbook.md` | 1-page decision matrix and walkthroughs for when and how to run all 5 Ask-mode slash prompts. |
| `scripts/ds_context_pack.py` | Zero-token stdlib Python CLI packaging `HEAD` SHA, Python/SQL/dbt diffs, test-tamper diffs, bounded eval logs, and schema-only probes (`<4k` tokens). |
| `scripts/trial_telemetry.py` | Read-only SQLite analyzer for `.copilot\session-store.db` (`assistant_usage_events`) comparing historical baseline vs. trial spend. |
| `scripts/install_overlay.ps1` | Safely installs the `.github/` + `.trial-kit/` overlay into any target work DS repo using `.git/info/exclude` (never edits company `.gitignore`). |
| `scripts/init_participant.ps1` | Scaffolds `trials/<your-handle>/` so every teammate can run and commit their own trial log back here. |
| `templates/` | Starter `NEGATIVE_KNOWLEDGE.md` and `trial-log.md`. |
| `trials/` | Per-teammate experiment logs, sanitized telemetry rollups, and AI-assisted verdicts. |

---

## 5-Minute Day-1 Quickstart

### 1. Clone & Create Your Participant Folder
```powershell
git clone <your-team-trial-repo-url> ds-ai-workflow-trial
cd ds-ai-workflow-trial
.\scripts\init_participant.ps1 -Name <your-handle>
```

### 2. Inspect Your Historical Baseline (Read-Only, 0 Tokens)
Run this directly in your own PowerShell terminal (defaults automatically to `%USERPROFILE%\.copilot\session-store.db`; pass `--db <path>` only if stored elsewhere):
```powershell
python .\scripts\trial_telemetry.py inspect
```

### 3. Install the Lightweight Overlay Into Your Target Work DS Repo
```powershell
.\scripts\install_overlay.ps1 -TargetRepo "C:\path\to\your-work-ds-repo" -Verify
```
- Adds overlay paths strictly to that target repo's `.git/info/exclude` (company `.gitignore` and PR diffs stay 100% clean).
- Refuses cleanly if `.github/copilot-instructions.md` is already tracked in the target repo.
- In VS Code (inside your work DS repo), run **`Chat: Open Customizations`** and verify only **one** workspace instructions file is loaded (avoiding duplicate prompt-token billing), then fill the 5-line repo stub at the bottom of `.github/copilot-instructions.md`.

### 4. Run 6 Real Tasks (4 Medium/High + 2 Low-Stakes)
- **Low stakes** (one-off query/plot/cleanup): 1 short thread on your budget model (`<= 15` lines replies). Skip cold audits.
- **Medium/High stakes** (feature pipeline, complex SQL/dbt model, PR, exec/ROI claim):
  1. *(Optional before complex changes)* Run `/option-0` in Ask mode before coding.
  2. Code in 1 lean thread on your budget model (`~50k–80k` token / `12–15` turn rollover via `/rollover`; `3×`-repeat hard stop).
  3. Pack a 0-token diff & test-tamper packet from your target work repo:
     ```powershell
     python "<trial-repo>\scripts\ds_context_pack.py" `
       --repo "." --base main `
       --intent "Verbatim business/metric requirement" `
       --invariants "grain=1 row per entity_id + as_of_date; no post-event cols" `
       --cmd "pytest -q" `
       --out ".\.trial-kit\out\audit_packet.md"
     ```
  4. Open a **brand-new Copilot Chat** (Ask mode, frontier model), attach `.trial-kit/out/audit_packet.md`, and run **`/cold-audit`** (plus **`/hostile-check`** for High-stakes ROI/causal claims).
  5. Log the task row in `trials/<your-handle>/trial-log.md` (sanitized—no company PII or proprietary SQL).

### 5. Generate Objective Telemetry & Trial Verdict
```powershell
python .\scripts\trial_telemetry.py report `
  --trial-start YYYY-MM-DD `
  --budget 100 `
  --out ".\trials\<your-handle>\telemetry_report.md"
```
Then open this Trial Repo in VS Code, start a fresh Copilot Chat, attach `docs/trial-protocol.md`, `trials/<your-handle>/trial-log.md`, and `trials/<your-handle>/telemetry_report.md`, and run **`/trial-summary`**. Save the verdict to `trials/<your-handle>/trial-verdict.md` and open a PR so the whole team learns from the results.
