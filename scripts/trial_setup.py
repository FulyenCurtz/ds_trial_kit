#!/usr/bin/env python3
"""Cross-platform stdlib Python CLI for installing, verifying, and removing the
DS AI Workflow Trial overlay in a target work Git repository (zero PowerShell,
UTF-8 no-BOM .git/info/exclude management) and scaffolding strictly local-only
trial logs.

Supports PyCharm + GitHub Copilot / Copilot CLI (primary) and VS Code Copilot
(secondary) via shared `.github/skills/<name>/SKILL.md` Agent Skills.

Subcommands:
  install     Install the lightweight .github/ + .trial-kit/ overlay into a target repo
  verify      Verify exclude isolation, <60-line cap, clean git status, and collision warnings
  uninstall   Safely remove kit-owned overlay files without disturbing pre-existing skills or git status
  init-local  Scaffold gitignored trials/local/trial-log.md inside this Trial Repo

Standard library only (Python 3.9+).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TRIAL_ROOT = Path(__file__).resolve().parent.parent

BEGIN_MARKER = "# BEGIN ds-ai-workflow-trial-kit"
END_MARKER = "# END ds-ai-workflow-trial-kit"
MANIFEST_REL = ".trial-kit/.managed-manifest.json"
NEG_KNOWLEDGE_REL = ".trial-kit/NEGATIVE_KNOWLEDGE.md"
INSTRUCTIONS_REL = ".github/copilot-instructions.md"

# Target work DS repo overlay (strictly 4 daily skills — trial-summary stays in
# the Trial Repo only and is never installed into company DS repos).
DAILY_SKILLS: Tuple[str, ...] = (
    "cold-audit",
    "hostile-check",
    "option-0",
    "rollover",
)

MANAGED_FILES: Tuple[Tuple[str, str, bool], ...] = (
    # (src_rel_in_trial_kit, dst_rel_in_target_repo, preserve_if_exists)
    (".github/copilot-instructions.md", ".github/copilot-instructions.md", True),
    (".github/skills/cold-audit/SKILL.md", ".github/skills/cold-audit/SKILL.md", False),
    (".github/skills/hostile-check/SKILL.md", ".github/skills/hostile-check/SKILL.md", False),
    (".github/skills/option-0/SKILL.md", ".github/skills/option-0/SKILL.md", False),
    (".github/skills/rollover/SKILL.md", ".github/skills/rollover/SKILL.md", False),
    ("scripts/ds_context_pack.py", ".trial-kit/ds_context_pack.py", False),
    ("templates/NEGATIVE_KNOWLEDGE.md", ".trial-kit/NEGATIVE_KNOWLEDGE.md", True),
)

# Exclude ONLY kit-owned skill folders — NEVER blanket-exclude `.github/skills/`
# so pre-existing user or company skills remain completely untouched.
FULL_EXCLUDE_ENTRIES: Tuple[str, ...] = (
    ".github/copilot-instructions.md",
    ".github/skills/cold-audit/",
    ".github/skills/hostile-check/",
    ".github/skills/option-0/",
    ".github/skills/rollover/",
    ".trial-kit/",
)

LEGACY_PROMPT_FILES: Tuple[str, ...] = (
    ".github/prompts/cold-audit.prompt.md",
    ".github/prompts/hostile-check.prompt.md",
    ".github/prompts/option-0.prompt.md",
    ".github/prompts/rollover.prompt.md",
)


def run_git(repo: Path, args: Sequence[str]) -> Tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def resolve_git_repo_and_exclude(target_repo: str) -> Tuple[Path, Path]:
    repo = Path(target_repo).resolve()
    if not repo.is_dir():
        raise RuntimeError(f"Target repository directory not found: {repo}")
    rc, out, _ = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip().lower() != "true":
        raise RuntimeError(f"Target is not a Git repository: {repo}")
    rc, rel, err = run_git(repo, ["rev-parse", "--git-path", "info/exclude"])
    if rc != 0 or not rel.strip():
        raise RuntimeError(f"Failed to resolve .git/info/exclude for {repo}: {err.strip()}")
    exclude_path = Path(rel.strip())
    if not exclude_path.is_absolute():
        exclude_path = repo / exclude_path
    return repo, exclude_path


def is_git_tracked(repo: Path, posix_rel: str) -> bool:
    rc, out, _ = run_git(repo, ["ls-files", "--", posix_rel])
    return rc == 0 and bool(out.strip())


def find_tracked_collisions(repo: Path) -> List[str]:
    collisions: List[str] = []
    for _, dst_rel, _ in MANAGED_FILES:
        if is_git_tracked(repo, dst_rel):
            collisions.append(dst_rel)
    for skill in DAILY_SKILLS:
        skill_dir = f".github/skills/{skill}"
        if is_git_tracked(repo, skill_dir) and f"{skill_dir}/SKILL.md" not in collisions:
            collisions.append(f"{skill_dir}/")
    if is_git_tracked(repo, ".trial-kit"):
        collisions.append(".trial-kit/")
    return collisions


def get_jetbrains_global_instructions_paths() -> List[Path]:
    """Return Windows and POSIX JetBrains / PyCharm global Copilot instruction paths."""
    raw_candidates: List[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        raw_candidates.append(
            Path(local_app_data) / "github-copilot" / "intellij" / "global-copilot-instructions.md"
        )
    else:
        raw_candidates.append(
            Path.home() / "AppData" / "Local" / "github-copilot" / "intellij" / "global-copilot-instructions.md"
        )
    raw_candidates.append(
        Path.home() / ".config" / "github-copilot" / "intellij" / "global-copilot-instructions.md"
    )
    deduped: List[Path] = []
    seen = set()
    for cand in raw_candidates:
        key = str(cand).lower() if sys.platform == "win32" else str(cand)
        if key not in seen:
            seen.add(key)
            deduped.append(cand)
    return deduped


def read_exclude_without_block(exclude_file: Path) -> List[str]:
    if not exclude_file.is_file():
        return []
    # utf-8-sig cleanly strips any legacy UTF-8 BOM without writing one back.
    raw = exclude_file.read_text(encoding="utf-8-sig", errors="replace")
    kept: List[str] = []
    in_block = False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped == BEGIN_MARKER:
            in_block = True
            continue
        if stripped == END_MARKER:
            in_block = False
            continue
        if not in_block:
            kept.append(line)
    # Trim trailing blank lines for clean idempotency
    while kept and kept[-1].strip() == "":
        kept.pop()
    return kept


def write_exclude_block(exclude_file: Path, entries: Sequence[str]) -> None:
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    kept = read_exclude_without_block(exclude_file)
    out_lines = list(kept)
    if entries:
        if out_lines:
            out_lines.append("")
        out_lines.append(BEGIN_MARKER)
        out_lines.extend(entries)
        out_lines.append(END_MARKER)
    text = ("\n".join(out_lines) + "\n") if out_lines else ""
    with exclude_file.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def load_manifest(repo: Path) -> Dict[str, Dict[str, bool]]:
    mpath = repo / MANIFEST_REL
    if not mpath.is_file():
        return {"preexisting": {}}
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("preexisting"), dict):
            return {"preexisting": {str(k): bool(v) for k, v in data["preexisting"].items()}}
    except Exception:
        pass
    return {"preexisting": {}}


def save_manifest(repo: Path, manifest: Dict[str, Dict[str, bool]]) -> None:
    mpath = repo / MANIFEST_REL
    mpath.parent.mkdir(parents=True, exist_ok=True)
    with mpath.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")


def cleanup_legacy_kit_prompts(repo: Path) -> List[str]:
    """Remove untracked legacy kit `.github/prompts/*.prompt.md` files from prior installs.

    Never touches git-tracked files or unrelated user prompts, and only removes
    `.github/prompts/` if it becomes completely empty.
    """
    removed: List[str] = []
    for rel in LEGACY_PROMPT_FILES:
        fp = repo / rel
        if not fp.is_file():
            continue
        if is_git_tracked(repo, rel):
            continue
        fp.unlink()
        removed.append(rel)
    prompts_dir = repo / ".github" / "prompts"
    if prompts_dir.is_dir() and not any(prompts_dir.iterdir()):
        prompts_dir.rmdir()
    return removed


def run_verify(repo: Path) -> int:
    errors = 0
    for entry in FULL_EXCLUDE_ENTRIES:
        probe = entry.rstrip("/")
        rc, _, _ = run_git(repo, ["check-ignore", "-q", "--", probe])
        if rc != 0:
            print(f"WARNING: NOT ignored by git: {probe}", file=sys.stderr)
            errors += 1

    inst_path = repo / INSTRUCTIONS_REL
    if not inst_path.is_file():
        print(f"WARNING: missing {INSTRUCTIONS_REL}", file=sys.stderr)
        errors += 1
    else:
        inst_lines = len(inst_path.read_text(encoding="utf-8-sig", errors="replace").splitlines())
        if inst_lines >= 60:
            print(
                f"WARNING: {INSTRUCTIONS_REL} has {inst_lines} lines (must be strictly < 60 lines).",
                file=sys.stderr,
            )
            errors += 1
        else:
            print(f"Line-cap check PASS: {INSTRUCTIONS_REL} = {inst_lines} / 60 lines.")

    for skill in DAILY_SKILLS:
        skill_file = repo / ".github" / "skills" / skill / "SKILL.md"
        if not skill_file.is_file():
            print(f"WARNING: missing .github/skills/{skill}/SKILL.md", file=sys.stderr)
            errors += 1

    # Warn about legacy .github/prompts/*.prompt.md files left over from earlier installs
    legacy_hits = [p for p in LEGACY_PROMPT_FILES if (repo / p).is_file()]
    if legacy_hits:
        print(
            "WARNING: Legacy deprecated prompt file(s) detected: "
            + ", ".join(legacy_hits)
            + ". Remove them to avoid duplicate slash commands now that Agent Skills (.github/skills/<name>/SKILL.md) are installed.",
            file=sys.stderr,
        )

    # Warn about other workspace instruction files that may double-bill system tokens
    extra_instructions: List[str] = []
    for candidate in ("AGENTS.md", "CLAUDE.md"):
        if (repo / candidate).is_file():
            extra_instructions.append(candidate)
    inst_dir = repo / ".github" / "instructions"
    if inst_dir.is_dir() and any(inst_dir.glob("*.instructions.md")):
        extra_instructions.append(".github/instructions/*.instructions.md")
    if extra_instructions:
        print(
            "WARNING: Additional workspace instruction file(s) detected: "
            + ", ".join(extra_instructions)
            + ". Check PyCharm (Settings -> Tools -> GitHub Copilot) or VS Code (Ctrl+Shift+P -> Chat: Open Customizations -> Instructions) to ensure Copilot is not double-billing instructions.",
            file=sys.stderr,
        )

    # Warn about JetBrains / PyCharm global Copilot instructions that stack on top of workspace instructions
    jb_hits: List[str] = []
    for jb_path in get_jetbrains_global_instructions_paths():
        if jb_path.is_file():
            jb_lines = len(jb_path.read_text(encoding="utf-8-sig", errors="replace").splitlines())
            jb_hits.append(f"{jb_path} ({jb_lines} lines)")
    if jb_hits:
        print(
            "WARNING: JetBrains / PyCharm global Copilot instructions detected: "
            + ", ".join(jb_hits)
            + ". Review Settings -> Tools -> GitHub Copilot so global rules do not stack onto or duplicate your <60-line workspace instructions.",
            file=sys.stderr,
        )

    rc, dirty, _ = run_git(
        repo,
        [
            "status",
            "--short",
            "--",
            ".github/copilot-instructions.md",
            ".github/skills/cold-audit/",
            ".github/skills/hostile-check/",
            ".github/skills/option-0/",
            ".github/skills/rollover/",
            *LEGACY_PROMPT_FILES,
            ".trial-kit/",
        ],
    )
    if rc != 0 or dirty.strip():
        print(f"WARNING: Git status shows overlay paths:\n{dirty.strip()}", file=sys.stderr)
        errors += 1

    if errors > 0:
        print(f"Verification FAILED with {errors} issue(s).", file=sys.stderr)
        return 1

    print("Verification PASS: all overlay files and 4 Agent Skills excluded via .git/info/exclude (UTF-8 no-BOM) and git status is clean.")
    print("IDE Checks:")
    print("  - PyCharm (Primary): Settings -> Tools -> GitHub Copilot (verify custom instructions & Agent Skills are active; reload/reopen Chat if newly installed; toggle active-file auto-context OFF before /cold-audit or /hostile-check).")
    print("  - VS Code (Secondary): Ctrl+Shift+P -> Chat: Open Customizations -> Instructions (confirm only 1 workspace instructions file is loaded; reload window if newly installed so Skills appear).")
    print("Note: .git/info/exclude hides files from Git only — configure Copilot Content Exclusions for sensitive workspace files.")
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    repo, exclude_file = resolve_git_repo_and_exclude(args.target_repo)
    collisions = find_tracked_collisions(repo)
    if collisions:
        print(
            f"REFUSED: The following overlay path(s) are ALREADY git-tracked in {repo}: "
            f"{', '.join(collisions)}. Will not overwrite or exclude company-tracked files.",
            file=sys.stderr,
        )
        return 2

    # 1. Remove any untracked legacy kit `.github/prompts/*.prompt.md` files from prior installs
    #    BEFORE rewriting `.git/info/exclude` so upgrading never leaves `.github/prompts/` dirty.
    cleaned_legacy = cleanup_legacy_kit_prompts(repo)

    # 2. Write UTF-8 no-BOM .git/info/exclude block BEFORE copying files
    write_exclude_block(exclude_file, FULL_EXCLUDE_ENTRIES)

    # 3. Load/record ownership manifest for preserve_if_exists paths before writing
    manifest = load_manifest(repo)
    preexisting = manifest["preexisting"]

    copied = 0
    preserved = 0
    for src_rel, dst_rel, preserve_if_exists in MANAGED_FILES:
        src_path = TRIAL_ROOT / src_rel
        dst_path = repo / dst_rel
        if not src_path.is_file():
            print(f"error: missing source file in trial kit: {src_path}", file=sys.stderr)
            return 1
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        already_there = dst_path.is_file()
        if preserve_if_exists and dst_rel not in preexisting:
            preexisting[dst_rel] = already_there
        if already_there and preserve_if_exists and not args.force:
            preserved += 1
            continue
        shutil.copy2(src_path, dst_path)
        copied += 1

    save_manifest(repo, manifest)
    (repo / ".trial-kit" / "out").mkdir(parents=True, exist_ok=True)

    legacy_note = f", cleaned_legacy_prompts={len(cleaned_legacy)}" if cleaned_legacy else ""
    print(
        f"Installed overlay into {repo} (copied={copied}, preserved={preserved}, "
        f"skills={len(DAILY_SKILLS)}{legacy_note}, exclude={exclude_file})."
    )
    if args.verify:
        return run_verify(repo)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    repo, _ = resolve_git_repo_and_exclude(args.target_repo)
    return run_verify(repo)


def cmd_uninstall(args: argparse.Namespace) -> int:
    repo, exclude_file = resolve_git_repo_and_exclude(args.target_repo)
    collisions = find_tracked_collisions(repo)
    if collisions:
        print(
            f"REFUSED: Tracked company path(s) detected: {', '.join(collisions)}. "
            "Aborting uninstall to avoid touching tracked files.",
            file=sys.stderr,
        )
        return 2

    manifest_exists = (repo / MANIFEST_REL).is_file()
    manifest = load_manifest(repo)
    preexisting = manifest.get("preexisting", {})
    preserved_notes: List[str] = []

    for _, dst_rel, preserve_if_exists in MANAGED_FILES:
        dst_path = repo / dst_rel
        if not dst_path.exists():
            continue
        if dst_rel == NEG_KNOWLEDGE_REL and not args.purge_notes:
            preserved_notes.append(dst_rel)
            continue
        if preexisting.get(dst_rel, False):
            preserved_notes.append(dst_rel)
            continue
        # Defense-in-depth: if uninstall is re-run without a manifest, never delete a
        # preserved user file unless its header proves it came from this kit.
        if preserve_if_exists and not manifest_exists and dst_rel == INSTRUCTIONS_REL:
            head = dst_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
            if not head or "API-Budget Edition" not in head[0]:
                preserved_notes.append(dst_rel)
                continue
        dst_path.unlink()

    out_dir = repo / ".trial-kit" / "out"
    if out_dir.is_dir():
        shutil.rmtree(out_dir)

    tk_dir = repo / ".trial-kit"
    notes_still_present = (repo / NEG_KNOWLEDGE_REL).is_file()

    if args.purge_notes:
        if tk_dir.is_dir():
            shutil.rmtree(tk_dir)
        notes_still_present = False
    else:
        # Keep .managed-manifest.json while .trial-kit/ is preserved so a follow-up
        # `uninstall --purge-notes` still remembers user-owned pre-existing files.
        if not notes_still_present:
            mpath = repo / MANIFEST_REL
            if mpath.is_file():
                mpath.unlink()
            if tk_dir.is_dir() and not any(tk_dir.iterdir()):
                tk_dir.rmdir()

    # Keep .trial-kit/ excluded whenever NEGATIVE_KNOWLEDGE.md is preserved so
    # git status stays 100% clean and internal notes cannot leak into company PRs.
    retained_entries: List[str] = []
    if notes_still_present:
        retained_entries.append(".trial-kit/")
    write_exclude_block(exclude_file, retained_entries)

    # Best-effort cleanup of untracked legacy kit prompt files & empty kit skill directories
    # ONLY — NEVER touch git-tracked files or pre-existing user/company skills/prompts.
    cleanup_legacy_kit_prompts(repo)
    skills_root = repo / ".github" / "skills"
    for skill in DAILY_SKILLS:
        sdir = skills_root / skill
        if sdir.is_dir() and not any(sdir.iterdir()):
            sdir.rmdir()
    if skills_root.is_dir() and not any(skills_root.iterdir()):
        skills_root.rmdir()

    print(f"Uninstalled overlay from {repo} (company .gitignore and any pre-existing .github/skills/ untouched).")
    if preserved_notes:
        print(
            "Preserved user-owned file(s): "
            + ", ".join(preserved_notes)
            + (
                " (kept .trial-kit/ in .git/info/exclude so git status remains clean; pass --purge-notes to delete .trial-kit/)."
                if notes_still_present
                else "."
            )
        )
    return 0


def cmd_init_local(args: argparse.Namespace) -> int:
    try:
        dt.datetime.strptime(args.trial_start, "%Y-%m-%d")
    except ValueError:
        print(f"error: invalid --trial-start '{args.trial_start}' (expected YYYY-MM-DD)", file=sys.stderr)
        return 2

    if args.budget <= 0:
        print("error: --budget must be positive", file=sys.stderr)
        return 2

    template_path = TRIAL_ROOT / "templates" / "trial-log.md"
    if not template_path.is_file():
        print(f"error: missing template: {template_path}", file=sys.stderr)
        return 1

    local_dir = TRIAL_ROOT / "trials" / "local"
    log_path = local_dir / "trial-log.md"
    if log_path.is_file() and not args.force:
        print(
            f"error: local trial log already exists at {log_path}. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    local_dir.mkdir(parents=True, exist_ok=True)
    content = template_path.read_text(encoding="utf-8")
    content = content.replace("{{TRIAL_START}}", args.trial_start)
    content = content.replace("{{BUDGET}}", str(args.budget))
    with log_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)

    # Confirm trials/local/trial-log.md is gitignored when inside a Git repo
    rc_repo, out_repo, _ = run_git(TRIAL_ROOT, ["rev-parse", "--is-inside-work-tree"])
    if rc_repo == 0 and out_repo.strip().lower() == "true":
        rc_ign, _, _ = run_git(TRIAL_ROOT, ["check-ignore", "-q", "--", "trials/local/trial-log.md"])
        if rc_ign != 0:
            print(
                "WARNING: trials/local/trial-log.md is NOT ignored by .gitignore! "
                "Do NOT commit individual trial logs to shared Git.",
                file=sys.stderr,
            )

    print(f"Initialized strictly local-only trial log: {log_path}")
    print("")
    print("Next 3 commands:")
    print("  1. Verify Copilot DB schema & Day-1 coverage (PyCharm Copilot & Copilot CLI primary; read-only, 0 temp files):")
    print("     python ./scripts/trial_telemetry.py inspect")
    print("  2. Install overlay (4 Agent Skills + copilot-instructions.md + .trial-kit/) into your target work DS repo:")
    print('     python ./scripts/trial_setup.py install --target-repo "<path-to-work-ds-repo>" --verify')
    print("  3. After 6 tasks, export private local telemetry & run /trial-summary locally:")
    print(
        f'     python ./scripts/trial_telemetry.py report --trial-start {args.trial_start} '
        f'--budget {args.budget} --out "./trials/local/telemetry_report.md"'
    )
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stdlib Python setup CLI for DS AI Workflow Trial Kit (PyCharm Copilot & Copilot CLI primary; VS Code secondary; zero PowerShell)."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_inst = sub.add_parser("install", help="Install local overlay into a target work DS Git repo")
    p_inst.add_argument("--target-repo", required=True, help="Path to target work DS Git repository")
    p_inst.add_argument("--verify", action="store_true", help="Run verification checks after install")
    p_inst.add_argument("--force", action="store_true", help="Overwrite preserved files on install")

    p_ver = sub.add_parser("verify", help="Verify installed overlay in a target work DS Git repo")
    p_ver.add_argument("--target-repo", required=True, help="Path to target work DS Git repository")

    p_un = sub.add_parser("uninstall", help="Safely uninstall kit-owned overlay files")
    p_un.add_argument("--target-repo", required=True, help="Path to target work DS Git repository")
    p_un.add_argument(
        "--purge-notes",
        action="store_true",
        help="Also delete .trial-kit/NEGATIVE_KNOWLEDGE.md and remove .trial-kit/ from .git/info/exclude",
    )

    p_init = sub.add_parser("init-local", help="Scaffold strictly local-only trials/local/trial-log.md")
    p_init.add_argument(
        "--trial-start",
        default=dt.date.today().strftime("%Y-%m-%d"),
        help="Trial start date in YYYY-MM-DD (default: today)",
    )
    p_init.add_argument("--budget", type=int, default=100, help="Monthly budget cap (default: 100)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing trials/local/trial-log.md")

    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        if args.subcommand == "install":
            return cmd_install(args)
        if args.subcommand == "verify":
            return cmd_verify(args)
        if args.subcommand == "uninstall":
            return cmd_uninstall(args)
        if args.subcommand == "init-local":
            return cmd_init_local(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
