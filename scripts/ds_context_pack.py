#!/usr/bin/env python3
"""Zero-token local context packager for Python + SQL / dbt PR and pipeline audits.

Produces a compact, token-bounded Markdown packet (.trial-kit/out/audit_packet.md)
designed for 1-shot stateless Ask-mode Cold Audits (zero tool loops, zero raw PII):
  - Pinned git HEAD SHA, branch, working-tree cleanliness, and UTC checked_at stamp
  - Verbatim Stakeholder Intent and Hard Invariants
  - Priority Test & Contract Tampering Watch (pytest / dbt schema.yml / tests/)
  - Filtered Python / SQL / dbt code diff (auto-excluding target/, lockfiles, data)
  - Optional bounded verification command output (full log redirected to disk)
  - Optional schema-only probe for local CSV/TSV/JSON files (strictly zero raw rows)

Standard library only (Python 3.9+). Safe on Windows PowerShell, Git Bash, and POSIX.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

CODE_EXTENSIONS = {
    ".py",
    ".sql",
    ".yml",
    ".yaml",
    ".toml",
    ".cfg",
    ".ini",
    ".sh",
    ".ps1",
}

EXCLUDED_DIRS = {
    "target",
    "dbt_packages",
    "logs",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".trial-kit",
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}

EXCLUDED_FILENAMES = {
    "poetry.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "uv.lock",
    "Pipfile.lock",
}

TAMPER_PATTERNS = re.compile(
    r"(assert\b|pytest\.mark\.skip|pytest\.mark\.xfail|not_null|unique\b|"
    r"relationships\b|accepted_values|severity\s*:|warn\b|threshold|atol|rtol|"
    r"tolerance|expected_|raise\s+AssertionError)",
    re.IGNORECASE,
)


def est_tokens(text: str) -> int:
    """Conservative token estimate: ceil(utf8_bytes / 3)."""
    byte_len = len(text.encode("utf-8", errors="replace"))
    return math.ceil(byte_len / 3)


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


def is_excluded_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if any(p in EXCLUDED_DIRS for p in parts):
        return True
    name = parts[-1] if parts else ""
    if name in EXCLUDED_FILENAMES:
        return True
    suffix = Path(name).suffix.lower()
    if suffix not in CODE_EXTENSIONS:
        return True
    return False


def is_test_or_contract_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lower()
    parts = norm.split("/")
    name = parts[-1] if parts else ""
    if "tests" in parts or "test" in parts:
        return True
    if name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
        return True
    if name == "dbt_project.yml":
        return True
    if name.endswith((".yml", ".yaml")) and (
        "models" in parts
        or "macros" in parts
        or "schema" in name
        or "source" in name
        or "contract" in name
    ):
        return True
    return False


def resolve_base_ref(repo: Path, requested_base: str) -> Tuple[str, str]:
    """Resolve base ref cleanly; fall back to master or HEAD~1 if needed."""
    candidates = [requested_base]
    for fb in ("main", "master", "origin/main", "origin/master", "HEAD~1"):
        if fb not in candidates:
            candidates.append(fb)
    for ref in candidates:
        rc, _, _ = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
        if rc == 0:
            note = "" if ref == requested_base else f" (fallback from `{requested_base}`)"
            return ref, note
    # Single-commit repo fallback: empty tree
    return "4b825dc642cb6eb9a060e54bf8d69288fbee4904", " (initial-commit empty tree)"


def split_unified_diff_by_file(diff_text: str) -> List[Tuple[str, str]]:
    """Split a unified git diff into (rel_path, file_diff_chunk) pairs."""
    chunks: List[Tuple[str, str]] = []
    current_path: Optional[str] = None
    current_lines: List[str] = []
    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_path is not None:
                chunks.append((current_path, "".join(current_lines)))
            m = re.match(r"^diff --git a/(.+?) b/(.+?)\s*$", line)
            current_path = m.group(2) if m else line.strip()
            current_lines = [line]
        else:
            if current_path is not None:
                current_lines.append(line)
    if current_path is not None:
        chunks.append((current_path, "".join(current_lines)))
    return chunks


def extract_tamper_alerts(test_chunks: Sequence[Tuple[str, str]]) -> List[str]:
    alerts: List[str] = []
    for path, chunk in test_chunks:
        for line in chunk.splitlines():
            if line.startswith("-") and not line.startswith("---"):
                body = line[1:].strip()
                if body and TAMPER_PATTERNS.search(body):
                    snippet = body[:140] + ("..." if len(body) > 140 else "")
                    alerts.append(f"- `{path}` removed/edited: `{snippet}`")
    return alerts


def infer_scalar_type(val: str) -> str:
    s = val.strip()
    if s == "" or s.lower() in {"null", "none", "na", "nan", "n/a"}:
        return "null"
    if s.lower() in {"true", "false"}:
        return "bool"
    try:
        int(s)
        return "int"
    except ValueError:
        pass
    try:
        float(s)
        return "float"
    except ValueError:
        pass
    if re.match(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?.*)?$", s):
        return "date/timestamp"
    return "str"


def probe_schema_file(file_path: Path, max_rows: int = 50000) -> str:
    """Emit strictly schema, inferred types, row count, and null % — ZERO raw values."""
    if not file_path.is_file():
        return f"- `{file_path}`: file not found"
    suffix = file_path.suffix.lower()
    col_types: Dict[str, set] = {}
    col_nulls: Dict[str, int] = {}
    row_count = 0
    truncated = False

    if suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        with file_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            reader = csv.DictReader(fh, delimiter=delim)
            fields = list(reader.fieldnames or [])
            for f in fields:
                col_types[f] = set()
                col_nulls[f] = 0
            for row in reader:
                if row_count >= max_rows:
                    truncated = True
                    break
                row_count += 1
                for f in fields:
                    t = infer_scalar_type(str(row.get(f, "") or ""))
                    if t == "null":
                        col_nulls[f] += 1
                    else:
                        col_types[f].add(t)
    elif suffix in {".json", ".jsonl"}:
        records: List[dict] = []
        with file_path.open("r", encoding="utf-8", errors="replace") as fh:
            if suffix == ".jsonl":
                for line in fh:
                    if len(records) >= max_rows:
                        truncated = True
                        break
                    line = line.strip()
                    if not line:
                        continue
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        records.append(obj)
            else:
                obj = json.loads(fh.read())
                if isinstance(obj, list):
                    if len(obj) > max_rows:
                        truncated = True
                    records = [r for r in obj[:max_rows] if isinstance(r, dict)]
                elif isinstance(obj, dict):
                    records = [obj]
        fields_set = []
        seen = set()
        for r in records:
            for k in r.keys():
                if k not in seen:
                    seen.add(k)
                    fields_set.append(str(k))
        for f in fields_set:
            col_types[f] = set()
            col_nulls[f] = 0
        for r in records:
            row_count += 1
            for f in fields_set:
                v = r.get(f)
                if v is None or v == "":
                    col_nulls[f] += 1
                else:
                    col_types[f].add(type(v).__name__)
    else:
        return f"- `{file_path.name}`: unsupported format `{suffix}` (supported: .csv, .tsv, .json, .jsonl)"

    rows_label = f"{row_count}{'+' if truncated else ''}"
    lines = [
        f"### Schema Probe: `{file_path.name}` (`rows={rows_label}`, `cols={len(col_types)}`, zero sample values emitted)",
        "| Column | Inferred Type(s) | Null % |",
        "| :--- | :--- | ---: |",
    ]
    for col in col_types:
        null_pct = (100.0 * col_nulls[col] / row_count) if row_count else 0.0
        types_str = ", ".join(sorted(col_types[col])) if col_types[col] else "all-null"
        lines.append(f"| `{col}` | `{types_str}` | {null_pct:.1f}% |")
    return "\n".join(lines)


def run_eval_cmd(repo: Path, cmd: str, log_path: Path, tail_lines: int = 25) -> str:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        cmd,
        cwd=str(repo),
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    combined = (proc.stdout or "") + (
        ("\n--- STDERR ---\n" + proc.stderr) if proc.stderr else ""
    )
    log_path.write_text(combined, encoding="utf-8", errors="replace")
    all_lines = combined.splitlines()
    shown = all_lines[-tail_lines:] if len(all_lines) > tail_lines else all_lines
    omitted = max(0, len(all_lines) - len(shown))
    status = "PASS (exit 0)" if proc.returncode == 0 else f"FAIL (exit {proc.returncode})"
    parts = [
        f"- **Command:** `{cmd}`",
        f"- **Status:** `{status}` (`full log: {log_path}`)",
    ]
    if omitted:
        parts.append(f"- *(Showing final {len(shown)} of {len(all_lines)} lines)*")
    parts.append("```text")
    parts.append("\n".join(shown) if shown else "(no output)")
    parts.append("```")
    return "\n".join(parts)


def build_packet(args: argparse.Namespace) -> Tuple[str, int]:
    repo = Path(args.repo).resolve()
    rc, _, err = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0:
        raise RuntimeError(f"Not a git repository: {repo} ({err.strip()})")

    checked_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _, branch_out, _ = run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = branch_out.strip() or "DETACHED"
    _, head_out, _ = run_git(repo, ["rev-parse", "--short", "HEAD"])
    head_sha = head_out.strip() or "UNBORN"
    _, status_out, _ = run_git(repo, ["status", "--short"])
    dirty_lines = [ln for ln in status_out.splitlines() if ln.strip()]
    base_ref, base_note = resolve_base_ref(repo, args.base)

    intent_text = args.intent or ""
    if args.intent_file:
        intent_text = Path(args.intent_file).read_text(encoding="utf-8").strip()
    if not intent_text.strip():
        intent_text = "[NOT PROVIDED — supply --intent for accurate grading]"

    # Gather diffs (committed base...HEAD, plus optional working tree)
    diff_range = f"{base_ref}...HEAD" if "..." not in base_ref and base_ref != "4b825dc642cb6eb9a060e54bf8d69288fbee4904" else f"{base_ref}..HEAD"
    if args.include_working_tree:
        _, raw_diff, _ = run_git(repo, ["diff", "--unified=3", base_ref])
    else:
        _, raw_diff, _ = run_git(repo, ["diff", "--unified=3", diff_range])

    all_chunks = split_unified_diff_by_file(raw_diff)
    included_chunks: List[Tuple[str, str]] = []
    skipped_paths: List[str] = []
    for path, chunk in all_chunks:
        if is_excluded_path(path):
            skipped_paths.append(path)
        else:
            included_chunks.append((path, chunk))

    test_chunks = [(p, c) for p, c in included_chunks if is_test_or_contract_path(p)]
    code_chunks = [(p, c) for p, c in included_chunks if not is_test_or_contract_path(p)]
    tamper_alerts = extract_tamper_alerts(test_chunks)

    # Assemble fixed high-priority header sections first
    sections: List[str] = []
    dirty_str = f"DIRTY ({len(dirty_lines)} modified/untracked)" if dirty_lines else "CLEAN"
    sections.append(
        "\n".join(
            [
                "# DS Audit Context Packet (0-Token Generated)",
                "",
                f"- **checked_at (UTC):** `{checked_at}`",
                f"- **Repo / Branch / HEAD:** `{repo.name}` | `{branch}` | `{head_sha}`",
                f"- **Base Ref:** `{base_ref}`{base_note} | **Working Tree:** `{dirty_str}`",
                f"- **Diff Scope:** `{'base -> working tree' if args.include_working_tree else diff_range}` | **Files Included:** `{len(included_chunks)}` (`{len(skipped_paths)}` non-code/excluded omitted)",
            ]
        )
    )

    sections.append(f"## Stakeholder Intent\n{intent_text.strip()}")

    invariants_text = (args.invariants or "").strip() or "[None specified — verify grain, null handling, leakage, and OOT validity]"
    sections.append(f"## Hard Invariants\n{invariants_text}")

    # Changed file manifest
    manifest_lines = ["## Changed Code / SQL / dbt Files"]
    if included_chunks:
        for p, c in included_chunks:
            tag = " *(TEST/CONTRACT)*" if is_test_or_contract_path(p) else ""
            added = sum(1 for ln in c.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
            removed = sum(1 for ln in c.splitlines() if ln.startswith("-") and not ln.startswith("---"))
            manifest_lines.append(f"- `{p}` (`+{added}/-{removed}`){tag}")
    else:
        manifest_lines.append("- *(No matching `.py`/`.sql`/`.yml` diffs found.)*")
    if skipped_paths:
        preview = ", ".join(f"`{p}`" for p in skipped_paths[:8])
        extra = f" (+{len(skipped_paths) - 8} more)" if len(skipped_paths) > 8 else ""
        manifest_lines.append(f"- *Excluded non-code/generated paths:* {preview}{extra}")
    sections.append("\n".join(manifest_lines))

    # Priority Test & Contract Tampering Watch
    tamper_lines = ["## Test & Contract Tampering Watch (PRIORITY)"]
    if not test_chunks:
        tamper_lines.append("- No test files (`tests/`, `*test*.py`) or dbt schema/contract YAMLs modified.")
    else:
        if tamper_alerts:
            tamper_lines.append("**Potential gate/assertion edits detected (inspect closely):**")
            tamper_lines.extend(tamper_alerts[:20])
        else:
            tamper_lines.append("- Test/contract files changed; no obvious assertion/dbt-test deletions detected.")
    sections.append("\n".join(tamper_lines))

    # Optional eval output
    if args.cmd:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = repo / out_path
        log_path = out_path.parent / "last_eval.log"
        eval_section = "## Verification Command Output\n" + run_eval_cmd(repo, args.cmd, log_path)
        sections.append(eval_section)

    # Optional schema-only probe(s)
    if args.schema_file:
        probe_parts = ["## Schema-Only Local File Probes (Zero Raw Rows)"]
        for sf in args.schema_file:
            p = Path(sf)
            if not p.is_absolute():
                p = repo / p
            probe_parts.append(probe_schema_file(p))
        sections.append("\n\n".join(probe_parts))

    header_blob = "\n\n---\n\n".join(sections)
    remaining_tokens = max(0, args.max_tokens - est_tokens(header_blob) - 120)

    # Fill remaining budget: test/contract diffs FIRST, then code/SQL diffs
    diff_sections: List[str] = []
    omitted_diffs: List[str] = []

    ordered_chunks = [("TEST/CONTRACT DIFF", test_chunks), ("CODE / SQL / DBT DIFF", code_chunks)]
    for label, group in ordered_chunks:
        if not group:
            continue
        group_blocks: List[str] = []
        for path, chunk in group:
            block = f"### `{path}`\n```diff\n{chunk.rstrip()}\n```"
            cost = est_tokens(block)
            if cost <= remaining_tokens:
                group_blocks.append(block)
                remaining_tokens -= cost
            elif remaining_tokens >= 180:
                # Truncate single large diff cleanly by character budget
                max_chars = remaining_tokens * 3 - 120
                trimmed = chunk[:max(200, max_chars)].rstrip()
                block = f"### `{path}` *(TRUNCATED to fit token cap)*\n```diff\n{trimmed}\n... [truncated]\n```"
                group_blocks.append(block)
                remaining_tokens = 0
                omitted_diffs.append(f"`{path}` (truncated)")
            else:
                omitted_diffs.append(f"`{path}` (omitted — over `--max-tokens {args.max_tokens}`)")
        if group_blocks:
            diff_sections.append(f"## {label}\n\n" + "\n\n".join(group_blocks))

    final_parts = [header_blob]
    if diff_sections:
        final_parts.extend(diff_sections)
    if omitted_diffs:
        final_parts.append(
            "## Budget Truncation Notice\nThe following diffs were truncated/omitted to stay within "
            f"`--max-tokens {args.max_tokens}`:\n- " + "\n- ".join(omitted_diffs)
        )

    packet = "\n\n---\n\n".join(final_parts) + "\n"
    return packet, est_tokens(packet)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pack a compact, 0-token Python/SQL/dbt diff & test-tamper audit packet."
    )
    parser.add_argument("--repo", default=".", help="Path to target Git repository (default: .)")
    parser.add_argument("--base", default="main", help="Base branch/ref for diff (default: main)")
    parser.add_argument("--intent", default="", help="Verbatim Stakeholder Intent string")
    parser.add_argument("--intent-file", default="", help="File containing verbatim Stakeholder Intent")
    parser.add_argument("--invariants", default="", help="Hard invariants (grain, KPI, leakage rules)")
    parser.add_argument(
        "--include-working-tree",
        action="store_true",
        help="Diff base against working tree (staged + unstaged) instead of committed HEAD",
    )
    parser.add_argument("--cmd", default="", help="Optional eval/test command (e.g., 'pytest -q')")
    parser.add_argument(
        "--schema-file",
        action="append",
        default=[],
        help="Optional local CSV/TSV/JSON file for schema/null-only probe (zero raw rows)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4000,
        help="Hard estimated token budget for the output packet (default: 4000)",
    )
    parser.add_argument(
        "--out",
        default=".trial-kit/out/audit_packet.md",
        help="Output markdown path (relative to --repo unless absolute)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        packet, tokens = build_packet(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    repo = Path(args.repo).resolve()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = repo / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(packet, encoding="utf-8")
    print(f"wrote {out_path} (~{tokens} est. tokens, {len(packet.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
