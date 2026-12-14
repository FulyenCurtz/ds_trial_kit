#!/usr/bin/env python3
"""Read-only SQLite telemetry analyzer for local Copilot session-store.db.

Safely reads `assistant_usage_events` via a temporary read-only snapshot (never
locking or mutating VS Code Copilot's live WAL/SHM database files) and compares
historical pre-trial baseline spend vs. Trial B spend against a monthly budget cap.

Privacy guarantee: queries ONLY metadata/numeric columns (timestamps, session IDs,
model names, token counts, costs). Prompt/response text is never read or emitted.

Standard library only (Python 3.9+).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import shutil
import sqlite3
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

COLUMN_CANDIDATES: Dict[str, Tuple[str, ...]] = {
    "timestamp": (
        "created_at",
        "timestamp",
        "event_time",
        "occurred_at",
        "recorded_at",
        "updated_at",
        "ts",
        "time",
        "date",
    ),
    "session_id": (
        "session_id",
        "conversation_id",
        "thread_id",
        "chat_id",
        "request_session_id",
        "session",
    ),
    "model": (
        "model",
        "model_id",
        "model_name",
        "engine",
        "deployment",
    ),
    "input_tokens": (
        "input_tokens",
        "prompt_tokens",
        "input_token_count",
        "tokens_in",
        "uncached_input_tokens",
        "prompt_token_count",
    ),
    "cache_read_tokens": (
        "cache_read_tokens",
        "cached_input_tokens",
        "cache_read_input_tokens",
        "cached_tokens",
        "prompt_cache_hit_tokens",
        "cache_hit_tokens",
    ),
    "cache_write_tokens": (
        "cache_write_tokens",
        "cache_creation_input_tokens",
        "cache_creation_tokens",
    ),
    "output_tokens": (
        "output_tokens",
        "completion_tokens",
        "output_token_count",
        "tokens_out",
        "completion_token_count",
    ),
    "total_tokens": (
        "total_tokens",
        "token_count",
        "total_token_count",
    ),
    "cost": (
        "cost_usd",
        "total_cost_usd",
        "estimated_cost_usd",
        "cost",
        "total_cost",
        "estimated_cost",
        "price_usd",
        "credits",
        "credit_cost",
        "premium_requests",
        "multiplier",
    ),
}


DEFAULT_COPILOT_DB = Path.home() / ".copilot" / "session-store.db"


@contextlib.contextmanager
def open_readonly_snapshot(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Read SQLite DB safely without locking or mutating live VS Code WAL files.

    3-tier Windows-safe strategy:
      1. Copy .db (+ optional -wal/-shm) into a throwaway temp dir and open query_only.
      2. If Windows holds a share lock during copy, use SQLite's native shared-read
         backup() API from a strict `?mode=ro` connection into an in-memory DB.
      3. Direct `?mode=ro` fallback with explicit permission/lock diagnostics.
    """
    if not db_path.is_file():
        raise FileNotFoundError(
            f"SQLite database not found: {db_path}\n"
            f"Tip: pass --db <path> if your Copilot folder is not at {DEFAULT_COPILOT_DB}"
        )

    with tempfile.TemporaryDirectory(prefix="ds_trial_telemetry_") as tmpdir:
        tmp_db = Path(tmpdir) / db_path.name
        conn: Optional[sqlite3.Connection] = None
        last_err: Optional[Exception] = None

        # Tier 1: isolated temp copy (zero lock contention on live source DB)
        try:
            shutil.copy2(db_path, tmp_db)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(db_path) + suffix)
                if sidecar.is_file():
                    try:
                        shutil.copy2(sidecar, Path(str(tmp_db) + suffix))
                    except OSError:
                        # On Windows, -shm can be byte-range locked; SQLite can still
                        # recover the copied -wal on our isolated temp snapshot.
                        pass
            conn = sqlite3.connect(str(tmp_db))
            conn.execute("PRAGMA query_only = ON;")
        except Exception as exc:
            last_err = exc
            if conn is not None:
                conn.close()
                conn = None

        # Tier 2: SQLite native shared-read backup() into :memory:
        if conn is None:
            src_conn: Optional[sqlite3.Connection] = None
            mem_conn: Optional[sqlite3.Connection] = None
            try:
                uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
                src_conn = sqlite3.connect(uri, uri=True, timeout=5.0)
                mem_conn = sqlite3.connect(":memory:")
                src_conn.backup(mem_conn)
                src_conn.close()
                src_conn = None
                mem_conn.execute("PRAGMA query_only = ON;")
                conn = mem_conn
            except Exception as exc:
                last_err = exc
                if src_conn is not None:
                    src_conn.close()
                if mem_conn is not None:
                    mem_conn.close()

        # Tier 3: direct strict read-only URI
        if conn is None:
            try:
                uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
                conn = sqlite3.connect(uri, uri=True, timeout=5.0)
            except Exception as exc:
                raise RuntimeError(
                    f"Unable to read SQLite DB '{db_path}' ({exc}; prior: {last_err}). "
                    "If VS Code holds an exclusive lock or your IDE terminal sandbox blocks "
                    "reading outside the workspace, run this command from a normal PowerShell "
                    "window (or briefly close VS Code and re-run)."
                ) from exc

        try:
            yield conn
        finally:
            conn.close()


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def get_table_columns(conn: sqlite3.Connection, table: str) -> List[Tuple[str, str]]:
    cur = conn.execute(f"PRAGMA table_info({quote_ident(table)})")
    rows = cur.fetchall()
    return [(str(r[1]), str(r[2])) for r in rows]


def auto_map_columns(
    cols: Sequence[Tuple[str, str]], overrides: Dict[str, str]
) -> Dict[str, Optional[str]]:
    lower_to_actual = {name.lower(): name for name, _ in cols}
    mapping: Dict[str, Optional[str]] = {}
    for role, candidates in COLUMN_CANDIDATES.items():
        if role in overrides:
            ov = overrides[role]
            if ov.lower() in lower_to_actual:
                mapping[role] = lower_to_actual[ov.lower()]
                continue
            raise ValueError(f"Override column '{ov}' for '{role}' not found in table columns.")
        chosen: Optional[str] = None
        for cand in candidates:
            if cand in lower_to_actual:
                chosen = lower_to_actual[cand]
                break
        if chosen is None:
            # Substring fallback (narrow)
            for cand in candidates[:4]:
                for lc, actual in lower_to_actual.items():
                    if cand in lc:
                        chosen = actual
                        break
                if chosen:
                    break
        mapping[role] = chosen
    return mapping


def parse_timestamp(val: Any) -> Optional[dt.datetime]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        num = float(val)
        if num > 1e12:  # epoch milliseconds
            num /= 1000.0
        if num <= 0:
            return None
        return dt.datetime.fromtimestamp(num, tz=dt.timezone.utc)
    s = str(val).strip()
    if not s:
        return None
    if s.isdigit():
        return parse_timestamp(int(s))
    s_norm = s.replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(s_norm)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
    return None


def to_float(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def parse_col_maps(raw_items: Sequence[str]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for item in raw_items:
        if "=" not in item:
            raise ValueError(f"Invalid --col-map '{item}'; expected role=column_name")
        k, v = item.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k not in COLUMN_CANDIDATES:
            raise ValueError(
                f"Unknown role '{k}' in --col-map. Valid roles: {', '.join(COLUMN_CANDIDATES)}"
            )
        result[k] = v
    return result


def cmd_inspect(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    overrides = parse_col_maps(args.col_map)
    with open_readonly_snapshot(db_path) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        print(f"Database: {db_path}")
        print(f"Tables ({len(tables)}): {', '.join(tables)}")
        if args.table not in tables:
            print(f"WARNING: table '{args.table}' not found!", file=sys.stderr)
            return 1
        cols = get_table_columns(conn, args.table)
        mapping = auto_map_columns(cols, overrides)
        row_count = conn.execute(
            f"SELECT COUNT(*) FROM {quote_ident(args.table)}"
        ).fetchone()[0]

        print(f"\nTable `{args.table}` — {row_count} rows")
        print("Columns:")
        for name, col_type in cols:
            print(f"  - {name} ({col_type or 'ANY'})")
        print("\nAuto-detected column mapping:")
        for role, actual in mapping.items():
            print(f"  - {role}: {actual or '(not detected)'}")

        ts_col = mapping.get("timestamp")
        if ts_col and row_count > 0:
            min_ts, max_ts = conn.execute(
                f"SELECT MIN({quote_ident(ts_col)}), MAX({quote_ident(ts_col)}) "
                f"FROM {quote_ident(args.table)}"
            ).fetchone()
            print(f"\nTimestamp span: {parse_timestamp(min_ts)} -> {parse_timestamp(max_ts)}")

        model_col = mapping.get("model")
        if model_col and row_count > 0:
            models = conn.execute(
                f"SELECT {quote_ident(model_col)}, COUNT(*) FROM {quote_ident(args.table)} "
                f"GROUP BY {quote_ident(model_col)} ORDER BY COUNT(*) DESC LIMIT 20"
            ).fetchall()
            print("Models observed:")
            for m, cnt in models:
                print(f"  - {m or '(null)'}: {cnt} calls")
    return 0


def summarize_window(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    calls = len(rows)
    if calls == 0:
        return {
            "calls": 0,
            "sessions": 0,
            "active_days": 0,
            "input_tokens": 0,
            "cache_read_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cache_hit_pct": None,
            "total_cost": 0.0,
            "mean_cost_per_session": 0.0,
            "median_cost_per_session": 0.0,
            "cost_per_active_day": 0.0,
            "projected_20d_cost": 0.0,
            "by_model": {},
            "top_sessions": [],
        }

    days = set()
    by_session: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens": 0, "cost": 0.0, "models": set()}
    )
    by_model: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens": 0, "cost": 0.0}
    )

    in_tok = 0
    cache_tok = 0
    out_tok = 0
    tot_tok = 0
    tot_cost = 0.0

    for r in rows:
        days.add(r["ts"].strftime("%Y-%m-%d"))
        in_tok += r["input_tokens"]
        cache_tok += r["cache_read_tokens"]
        out_tok += r["output_tokens"]
        tot_tok += r["total_tokens"]
        tot_cost += r["cost"]

        sid = r["session_id"]
        by_session[sid]["calls"] += 1
        by_session[sid]["tokens"] += r["total_tokens"]
        by_session[sid]["cost"] += r["cost"]
        by_session[sid]["models"].add(r["model"])

        m = r["model"]
        by_model[m]["calls"] += 1
        by_model[m]["tokens"] += r["total_tokens"]
        by_model[m]["cost"] += r["cost"]

    sess_costs = [v["cost"] for v in by_session.values()]
    active_days = len(days)
    cost_per_day = tot_cost / active_days if active_days else 0.0

    denom = in_tok + cache_tok
    cache_hit_pct = (100.0 * cache_tok / denom) if (cache_tok > 0 and denom > 0) else None

    top_sessions = sorted(
        (
            {
                "session": (sid[:10] + "..." if len(sid) > 13 else sid),
                "calls": v["calls"],
                "tokens": v["tokens"],
                "cost": v["cost"],
                "models": ", ".join(sorted(v["models"])),
            }
            for sid, v in by_session.items()
        ),
        key=lambda x: (x["cost"], x["tokens"]),
        reverse=True,
    )[:5]

    return {
        "calls": calls,
        "sessions": len(by_session),
        "active_days": active_days,
        "input_tokens": in_tok,
        "cache_read_tokens": cache_tok,
        "output_tokens": out_tok,
        "total_tokens": tot_tok,
        "cache_hit_pct": cache_hit_pct,
        "total_cost": tot_cost,
        "mean_cost_per_session": statistics.mean(sess_costs) if sess_costs else 0.0,
        "median_cost_per_session": statistics.median(sess_costs) if sess_costs else 0.0,
        "cost_per_active_day": cost_per_day,
        "projected_20d_cost": cost_per_day * 20.0,
        "by_model": dict(by_model),
        "top_sessions": top_sessions,
    }


def fmt_pct_delta(base: float, trial: float) -> str:
    if base <= 0:
        return "n/a"
    delta = ((trial - base) / base) * 100.0
    sign = "+" if delta > 0 else ""
    return f"{sign}{delta:.1f}%"


def cmd_report(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    overrides = parse_col_maps(args.col_map)
    trial_start = dt.datetime.strptime(args.trial_start, "%Y-%m-%d").replace(
        tzinfo=dt.timezone.utc
    )
    baseline_start = trial_start - dt.timedelta(days=args.baseline_days)
    if args.trial_end:
        trial_end = (
            dt.datetime.strptime(args.trial_end, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
            + dt.timedelta(days=1)
        )
    else:
        trial_end = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)

    with open_readonly_snapshot(db_path) as conn:
        cols = get_table_columns(conn, args.table)
        if not cols:
            print(f"error: table '{args.table}' not found or empty schema", file=sys.stderr)
            return 1
        mapping = auto_map_columns(cols, overrides)
        ts_col = mapping.get("timestamp")
        if not ts_col:
            print(
                "error: could not auto-detect timestamp column; run `inspect` and pass --col-map timestamp=<col>",
                file=sys.stderr,
            )
            return 1

        select_roles = [r for r, c in mapping.items() if c is not None]
        sql = (
            "SELECT "
            + ", ".join(f"{quote_ident(mapping[r])} AS {quote_ident(r)}" for r in select_roles)
            + f" FROM {quote_ident(args.table)}"
        )
        cur = conn.execute(sql)
        raw_rows = cur.fetchall()

    baseline_rows: List[Dict[str, Any]] = []
    trial_rows: List[Dict[str, Any]] = []
    unparsed_ts = 0

    for tup in raw_rows:
        rec = dict(zip(select_roles, tup))
        ts = parse_timestamp(rec.get("timestamp"))
        if ts is None:
            unparsed_ts += 1
            continue
        in_tok = int(to_float(rec.get("input_tokens")))
        cache_tok = int(to_float(rec.get("cache_read_tokens")))
        cw_tok = int(to_float(rec.get("cache_write_tokens")))
        out_tok = int(to_float(rec.get("output_tokens")))
        tot_tok = int(to_float(rec.get("total_tokens")))
        if tot_tok == 0:
            tot_tok = in_tok + cache_tok + cw_tok + out_tok
        normalized = {
            "ts": ts,
            "session_id": str(rec.get("session_id") or f"day-{ts.strftime('%Y%m%d')}"),
            "model": str(rec.get("model") or "unknown"),
            "input_tokens": in_tok,
            "cache_read_tokens": cache_tok,
            "output_tokens": out_tok,
            "total_tokens": tot_tok,
            "cost": to_float(rec.get("cost")),
        }
        if baseline_start <= ts < trial_start:
            baseline_rows.append(normalized)
        elif trial_start <= ts < trial_end:
            trial_rows.append(normalized)

    base = summarize_window(baseline_rows)
    trial = summarize_window(trial_rows)
    cost_col = mapping.get("cost")
    has_cost = cost_col is not None
    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = [
        "# Copilot API Telemetry Report (Baseline vs. Trial)",
        "",
        f"- **Generated (UTC):** `{generated_at}`",
        f"- **Source Table:** `{args.table}` (read-only snapshot; zero prompt text accessed)",
        f"- **Baseline Window:** `{baseline_start.strftime('%Y-%m-%d')}` to `{(trial_start - dt.timedelta(days=1)).strftime('%Y-%m-%d')}` (`{args.baseline_days}` days)",
        f"- **Trial Window:** `{trial_start.strftime('%Y-%m-%d')}` to `{(trial_end - dt.timedelta(days=1)).strftime('%Y-%m-%d')}`",
        f"- **Monthly Budget Cap:** `${args.budget:.2f}` (`${args.budget / 20.0:.2f}/workday` across 20 workdays)",
        f"- **Detected Cost Column:** `{cost_col or 'NONE (token-only mode)'}`"
        + (f" | **Unparsed Timestamp Rows:** `{unparsed_ts}`" if unparsed_ts else ""),
        "",
        "## 1. Baseline vs. Trial Summary",
        "",
        "| Metric | Historical Baseline | Trial Window | Delta |",
        "| :--- | ---: | ---: | ---: |",
        f"| API Calls | {base['calls']:,} | {trial['calls']:,} | {fmt_pct_delta(base['calls'], trial['calls'])} |",
        f"| Unique Sessions | {base['sessions']:,} | {trial['sessions']:,} | {fmt_pct_delta(base['sessions'], trial['sessions'])} |",
        f"| Active Workdays | {base['active_days']:,} | {trial['active_days']:,} | — |",
        f"| Total Tokens | {base['total_tokens']:,} | {trial['total_tokens']:,} | {fmt_pct_delta(base['total_tokens'], trial['total_tokens'])} |",
        f"| Avg Tokens / Session | {int(base['total_tokens'] / base['sessions']) if base['sessions'] else 0:,} | {int(trial['total_tokens'] / trial['sessions']) if trial['sessions'] else 0:,} | {fmt_pct_delta((base['total_tokens'] / base['sessions']) if base['sessions'] else 0, (trial['total_tokens'] / trial['sessions']) if trial['sessions'] else 0)} |",
    ]
    if base["cache_hit_pct"] is not None or trial["cache_hit_pct"] is not None:
        b_c = f"{base['cache_hit_pct']:.1f}%" if base["cache_hit_pct"] is not None else "n/a"
        t_c = f"{trial['cache_hit_pct']:.1f}%" if trial["cache_hit_pct"] is not None else "n/a"
        lines.append(f"| Prompt Cache Hit Rate | {b_c} | {t_c} | — |")
    if has_cost:
        lines.extend(
            [
                f"| Total Spend / Credits | {base['total_cost']:.4f} | {trial['total_cost']:.4f} | {fmt_pct_delta(base['total_cost'], trial['total_cost'])} |",
                f"| Mean Spend / Session | {base['mean_cost_per_session']:.4f} | {trial['mean_cost_per_session']:.4f} | {fmt_pct_delta(base['mean_cost_per_session'], trial['mean_cost_per_session'])} |",
                f"| Median Spend / Session | {base['median_cost_per_session']:.4f} | {trial['median_cost_per_session']:.4f} | {fmt_pct_delta(base['median_cost_per_session'], trial['median_cost_per_session'])} |",
                f"| Spend / Active Workday | {base['cost_per_active_day']:.4f} | {trial['cost_per_active_day']:.4f} | {fmt_pct_delta(base['cost_per_active_day'], trial['cost_per_active_day'])} |",
                f"| **Projected 20-Day Monthly Pace** | **{base['projected_20d_cost']:.2f}** | **{trial['projected_20d_cost']:.2f}** | **{fmt_pct_delta(base['projected_20d_cost'], trial['projected_20d_cost'])}** |",
            ]
        )

    lines.extend(["", "## 2. Trial Model Mix", "", "| Model | API Calls | Total Tokens | Spend / Credits |", "| :--- | ---: | ---: | ---: |"])
    if trial["by_model"]:
        for m, stats in sorted(
            trial["by_model"].items(), key=lambda kv: (kv[1]["cost"], kv[1]["tokens"]), reverse=True
        ):
            lines.append(f"| `{m}` | {stats['calls']:,} | {stats['tokens']:,} | {stats['cost']:.4f} |")
    else:
        lines.append("| *(no trial rows yet)* | 0 | 0 | 0.0000 |")

    lines.extend(["", "## 3. Top 5 Highest-Spend Trial Sessions (Runaway-Loop Check)", "", "| Session (Truncated) | API Calls | Total Tokens | Spend / Credits | Model(s) |", "| :--- | ---: | ---: | ---: | :--- |"])
    if trial["top_sessions"]:
        for s in trial["top_sessions"]:
            lines.append(
                f"| `{s['session']}` | {s['calls']:,} | {s['tokens']:,} | {s['cost']:.4f} | `{s['models']}` |"
            )
    else:
        lines.append("| *(no trial sessions yet)* | 0 | 0 | 0.0000 | — |")

    report = "\n".join(lines) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"wrote {out_path} (baseline_calls={base['calls']}, trial_calls={trial['calls']})")
    else:
        print(report)
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only analyzer for local Copilot session-store.db usage telemetry."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect table schema and auto-detected column mappings")
    p_ins.add_argument(
        "--db",
        default=str(DEFAULT_COPILOT_DB),
        help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})",
    )
    p_ins.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_ins.add_argument("--col-map", action="append", default=[], help="Override mapping: role=col")

    p_rep = sub.add_parser("report", help="Generate Baseline vs. Trial Markdown telemetry report")
    p_rep.add_argument(
        "--db",
        default=str(DEFAULT_COPILOT_DB),
        help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})",
    )
    p_rep.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_rep.add_argument("--trial-start", required=True, help="Trial start date (YYYY-MM-DD, UTC)")
    p_rep.add_argument("--trial-end", default="", help="Optional trial end date (YYYY-MM-DD, UTC)")
    p_rep.add_argument("--baseline-days", type=int, default=14, help="Days before trial-start for baseline (default: 14)")
    p_rep.add_argument("--budget", type=float, default=100.0, help="Monthly cap in credits/USD (default: 100)")
    p_rep.add_argument("--col-map", action="append", default=[], help="Override mapping: role=col")
    p_rep.add_argument("--out", default="", help="Output Markdown path (omit for stdout)")

    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        if args.subcommand == "inspect":
            return cmd_inspect(args)
        if args.subcommand == "report":
            return cmd_report(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
