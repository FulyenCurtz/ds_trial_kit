# Team Trial Results (`trials/`)

Every DS teammate running the 6-task trial creates their own folder here so the whole team can compare cost deltas, catch rates, and friction objectively.

## How to Run & Contribute Your Trial

1. **Initialize your folder:**
   ```powershell
   .\scripts\init_participant.ps1 -Name <your-handle> -TrialStart YYYY-MM-DD -Budget 100
   ```
2. **Log 6 real tasks** (4 Medium/High + 2 Low-stakes) in `trials/<your-handle>/trial-log.md`. Keep task descriptions abstract—never paste proprietary SQL, table contents, or PII.
3. **Export sanitized aggregate telemetry** from your local Copilot DB (run directly in PowerShell; defaults to `%USERPROFILE%\.copilot\session-store.db`, or pass `--db <path>`):
   ```powershell
   python .\scripts\trial_telemetry.py report `
     --trial-start YYYY-MM-DD `
     --budget 100 `
     --out ".\trials\<your-handle>\telemetry_report.md"
   ```
4. **Generate your objective verdict:** Open this repo in VS Code, open a fresh Copilot Chat (Ask mode), attach `docs/trial-protocol.md`, `docs/research-foundations.md`, `trials/<your-handle>/trial-log.md`, and `trials/<your-handle>/telemetry_report.md`, and run **`/trial-summary`**. Save the output to `trials/<your-handle>/trial-verdict.md`.
5. **Commit & PR back to the team repo:** Verify `git status` and `git diff --staged` contain zero raw diffs, zero `.db` files, and zero PII before opening your PR.

## Running a Team-Wide Rollup

Once 2+ teammates have committed their `trials/<handle>/` folders, open a fresh Ask-mode Copilot Chat, attach `docs/trial-protocol.md` plus all teammates' `trial-log.md` and `telemetry_report.md` files, and run **`/trial-summary`** to generate `trials/team-rollup-verdict.md`.

See [`trials/_example/trial-log.md`](_example/trial-log.md) for a worked synthetic format example.
