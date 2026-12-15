# Local Trial Results (`trials/`)

> **Strict Local-Only Policy:** Everything under `trials/` (except this README and `trials/_example/`) is **`.gitignore`d by default**. Individual trial logs, telemetry reports, and verdicts stay **strictly private on each participant's workstation** and are **NEVER committed to shared Git**.

## How to Run Your Private Local Trial

1. **Initialize your local trial folder (`trials/local/` — gitignored):**
   ```powershell
   python ./scripts/trial_setup.py init-local --trial-start YYYY-MM-DD --budget 100
   ```
   Fill in your `IDE (PyCharm / Copilot CLI / VS Code)` metadata line at the top of `trials/local/trial-log.md`.
2. **Verify Day-1 telemetry coverage (read-only, 0 temp files):**
   ```powershell
   python ./scripts/trial_telemetry.py inspect
   ```
   - **Primary (PyCharm Copilot & Copilot CLI):** Run 1 short Ask-mode turn, then re-run `inspect` to confirm row count increments by `+1` and verify `total_nano_aiu` (`AIC` + `Est. USD @ --usd-per-aic 0.01`).
   - **Secondary (VS Code Copilot Chat):** Standard VS Code Chat does not populate `assistant_usage_events`; record observed spend from your corporate Copilot billing portal in the `Manual Spend (Fallback)` column of `trials/local/trial-log.md`.
3. **Log 6 real tasks locally** (4 Medium/High + 2 Low-stakes) in `trials/local/trial-log.md` (recording `Session ID(s)` if you want filtered telemetry, and `Manual Spend (Fallback)` for VS Code). See [docs/skills-playbook.md](../docs/skills-playbook.md) for the 5 Agent Skills walkthrough.
4. **Export your private local telemetry report (PyCharm Copilot & Copilot CLI):**
   ```powershell
   python ./scripts/trial_telemetry.py report --trial-start YYYY-MM-DD --budget 100 --usd-per-aic 0.01 --out "./trials/local/telemetry_report.md"
   ```
   *(Optional: pass `--session-id <id>` or `--session-file <path>` to filter strictly to your 6 trial sessions.)*
5. **Run your private End-of-Trial Verdict:** Open this Trial Repo in **PyCharm** (primary) or **VS Code** (secondary), start a **brand-new Copilot Chat** manually set to **Ask** mode, attach `docs/trial-protocol.md`, `docs/research-foundations.md`, `trials/local/trial-log.md`, and `trials/local/telemetry_report.md`, and run **`/trial-summary`**. Save the output locally to `trials/local/trial-verdict.md` (**do not commit**).

## Optional Leadership / Team Compilation (Offline Only)

Participation is strictly voluntary and evaluates **AI workflow tooling only** (never individual performance). If your Director or team lead requests trial learnings, teammates may voluntarily share sanitized summaries directly with leadership to compile offline—nothing from `trials/local/` should ever be pushed to shared Git.

See [`trials/_example/trial-log.md`](_example/trial-log.md) for a clearly labeled synthetic format example.
