#!/usr/bin/env python3
"""Read-only, zero-temp-copy SQLite telemetry analyzer for local Copilot session-store.db.

Safely reads `assistant_usage_events` using SQLite's native shared-read `?mode=ro`
`backup()` directly into `:memory:` (NEVER copying conversation DBs to %TEMP% and
NEVER mutating or locking live WAL/SHM files).

Privacy guarantee:
  - Queries ONLY metadata/numeric columns (timestamps, session IDs, model names,
    token counts, costs/units). Prompt/response text is NEVER read or emitted.
  - Output reports are strictly LOCAL ONLY — never commit individual telemetry to Git.

Standard library only (Python 3.9+).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

CURRENCY_COST_CANDIDATES: Tuple[str, ...] = (
    "cost_usd",
    "total_cost_usd",
    "estimated_cost_usd",
    "price_usd",
    "total_cost",
    "estimated_cost",
    "cost",
)

UNIT_COST_CANDIDATES: Tuple[str, ...] = (
    "credits",
    "credit_cost",
    "premium_requests",
    "multiplier",
)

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
    "cost": CURRENCY_COST_CANDIDATES + UNIT_COST_CANDIDATES,
}

# Substring exclusions to prevent partial/component columns from hijacking roles
SUBSTRING_EXCLUSIONS: Dict[str, Tuple[str, ...]] = {
    "cost": ("input_cost", "output_cost", "cache_cost", "cached_cost", "prompt_cost"),
    "session_id": ("parent_session",),
}

DEFAULT_COPILOT_DB = Path.home() / ".copilot" / "session-store.db"


@contextlib.contextmanager
def open_readonly_snapshot(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Read SQLite DB safely with ZERO temp files written to disk.

    2-tier zero-disk-copy strategy:
      1. Shared-read `?mode=ro` connection backed up atomically into `:memory:`
         via SQLite's native `backup()` API (WAL-consistent, no %TEMP% residue).
      2. Direct `?mode=ro` fallback with `PRAGMA query_only = ON`.
    Fails loudly if the DB cannot be read (never silently drops WAL data).
    """
    if not db_path.is_file():
        raise FileNotFoundError(
            f"SQLite database not found: {db_path}\n"
            f"Tip: pass --db <path> if your Copilot DB is not at {DEFAULT_COPILOT_DB}"
        )

    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn: Optional[sqlite3.Connection] = None
    last_err: Optional[Exception] = None

    # Tier 1: atomic in-memory backup from strict read-only URI
    src_conn: Optional[sqlite3.Connection] = None
    mem_conn: Optional[sqlite3.Connection] = None
    try:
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

    # Tier 2: direct strict read-only URI
    if conn is None:
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=5.0)
            conn.execute("PRAGMA query_only = ON;")
        except Exception as exc:
            raise RuntimeError(
                f"Unable to read SQLite DB '{db_path}' ({exc}; prior: {last_err}). "
                "Run this command from your normal terminal (outside IDE agent sandboxes), "
                "or briefly close the Copilot client if it holds an exclusive lock."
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
            exclusions = SUBSTRING_EXCLUSIONS.get(role, ())
            for cand in candidates[:4]:
                for lc, actual in lower_to_actual.items():
                    if any(ex in lc for ex in exclusions):
                        continue
                    if cand in lc:
                        chosen = actual
                        break
                if chosen:
                    break
        mapping[role] = chosen
    return mapping


def detect_cost_unit(cost_col: Optional[str], explicit_unit: str) -> Tuple[str, bool]:
    """Return (unit_label, is_currency_usd_comparable)."""
    if explicit_unit.strip():
        u = explicit_unit.strip()
        return u, u.upper() in {"USD", "$", "DOLLARS"}
    if not cost_col:
        return "none", False
    lc = cost_col.lower()
    if lc in CURRENCY_COST_CANDIDATES or "usd" in lc or "dollar" in lc or "price" in lc:
        return "USD", True
    if lc in UNIT_COST_CANDIDATES:
        return lc, False
    # Custom override column with unknown unit: display raw column name, do not assume USD
    return lc, False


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
        k, v = k.strip(), v.strip()
        if k not in COLUMN_CANDIDATES:
            raise ValueError(
                f"Unknown role '{k}' in --col-map. Valid roles: {', '.join(COLUMN_CANDIDATES)}"
            )
        result[k] = v
    return result


def resolve_timezone(tz_mode: str) -> Tuple[dt.tzinfo, str]:
    if tz_mode.lower() == "utc":
        return dt.timezone.utc, "UTC"
    local_tz = dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
    tz_label = dt.datetime.now(local_tz).tzname() or "local"
    return local_tz, f"local ({tz_label})"


def resolve_cache_mode(rows: Sequence[Dict[str, Any]], requested: str) -> Tuple[str, str]:
    if requested in ("included", "additive"):
        return requested, "explicit"
    cached_rows = [r for r in rows if r["cache_read_tokens"] > 0]
    if not cached_rows:
        return "included", "default (no cached rows observed)"
    included_like = sum(1 for r in cached_rows if r["input_tokens"] >= r["cache_read_tokens"] and r["input_tokens"] > 0)
    if included_like / len(cached_rows) >= 0.8:
        return "included", "auto-detected (input_tokens includes cache_read_tokens)"
    return "additive", "auto-detected (input_tokens excludes cache_read_tokens)"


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
        print(f"Database: {db_path} (read via in-memory ?mode=ro snapshot; zero temp files)")
        print(f"Tables ({len(tables)}): {', '.join(tables)}")
        if args.table not in tables:
            print(f"WARNING: table '{args.table}' not found!", file=sys.stderr)
            return 1
        cols = get_table_columns(conn, args.table)
        mapping = auto_map_columns(cols, overrides)
        cost_unit, is_curr = detect_cost_unit(mapping.get("cost"), args.cost_unit)
        row_count = conn.execute(
            f"SELECT COUNT(*) FROM {quote_ident(args.table)}"
        ).fetchone()[0]

        print(f"\nTable `{args.table}` — {row_count} rows")
        print("Columns:")
        for name, col_type in cols:
            print(f"  - {name} ({col_type or 'ANY'})")
        print("\nAuto-detected column mapping:")
        for role, actual in mapping.items():
            extra = ""
            if role == "cost" and actual:
                extra = f" [unit={cost_unit}, usd_comparable={is_curr}]"
            print(f"  - {role}: {actual or '(not detected)'}{extra}")

        ts_col = mapping.get("timestamp")
        if ts_col and row_count > 0:
            min_ts, max_ts = conn.execute(
                f"SELECT MIN({quote_ident(ts_col)}), MAX({quote_ident(ts_col)}) "
                f"FROM {quote_ident(args.table)}"
            ).fetchone()
            print(f"\nTimestamp span (UTC): {parse_timestamp(min_ts)} -> {parse_timestamp(max_ts)}")

        model_col = mapping.get("model")
        if model_col and row_count > 0:
            models = conn.execute(
                f"SELECT {quote_ident(model_col)}, COUNT(*) FROM {quote_ident(args.table)} "
                f"GROUP BY {quote_ident(model_col)} ORDER BY COUNT(*) DESC LIMIT 20"
            ).fetchall()
            print("Models observed:")
            for m, cnt in models:
                print(f"  - {m or '(null)'}: {cnt} calls")

        # 1-row numeric/metadata-only sanity sample (NEVER reads prompt/response text)
        safe_roles = [r for r in ("timestamp", "model", "input_tokens", "cache_read_tokens", "output_tokens", "total_tokens", "cost") if mapping.get(r)]
        if safe_roles and row_count > 0:
            order_clause = f" ORDER BY {quote_ident(ts_col)} DESC" if ts_col else ""
            sel = ", ".join(f"{quote_ident(mapping[r])} AS {quote_ident(r)}" for r in safe_roles)
            sample = conn.execute(f"SELECT {sel} FROM {quote_ident(args.table)}{order_clause} LIMIT 1").fetchone()
            if sample:
                print("\nLatest row (numeric/metadata-only sanity sample — zero prompt text accessed):")
                for role, val in zip(safe_roles, sample):
                    print(f"  - {role}: {val}")

        print("\nDay-1 Empirical Coverage Check (Mandatory Before Task 1):")
        print("  1. Note the row count above.")
        print("  2. Run 1 short VS Code Copilot Ask-mode turn.")
        print("  3. Re-run `inspect` and verify row count incremented by +1 (if not, VS Code Chat logs elsewhere — use the Manual Spend column in trials/local/trial-log.md).")
    return 0


def summarize_window(rows: Sequence[Dict[str, Any]], tz: dt.tzinfo, cache_mode: str) -> Dict[str, Any]:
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

    days: Set[str] = set()
    by_session: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens": 0, "cost": 0.0, "models": set()}
    )
    by_model: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens": 0, "cost": 0.0}
    )

    in_tok = 0
    cache_tok = 0
    cw_tok = 0
    out_tok = 0
    tot_tok = 0
    tot_cost = 0.0

    for r in rows:
        local_day = r["ts"].astimezone(tz).strftime("%Y-%m-%d")
        days.add(local_day)
        r_in = r["input_tokens"]
        r_cache = r["cache_read_tokens"]
        r_cw = r["cache_write_tokens"]
        r_out = r["output_tokens"]
        r_tot = r["raw_total_tokens"]
        if r_tot == 0:
            if cache_mode == "included":
                r_tot = r_in + r_out
            else:
                r_tot = r_in + r_cache + r_cw + r_out

        in_tok += r_in
        cache_tok += r_cache
        cw_tok += r_cw
        out_tok += r_out
        tot_tok += r_tot
        tot_cost += r["cost"]

        sid = r["session_id"]
        by_session[sid]["calls"] += 1
        by_session[sid]["tokens"] += r_tot
        by_session[sid]["cost"] += r["cost"]
        by_session[sid]["models"].add(r["model"])

        m = r["model"]
        by_model[m]["calls"] += 1
        by_model[m]["tokens"] += r_tot
        by_model[m]["cost"] += r["cost"]

    sess_costs = [v["cost"] for v in by_session.values()]
    active_days = len(days)
    cost_per_day = tot_cost / active_days if active_days else 0.0

    if cache_tok > 0:
        if cache_mode == "included":
            denom = in_tok
        else:
            denom = in_tok + cache_tok
        cache_hit_pct: Optional[float] = min(100.0, (100.0 * cache_tok / denom)) if denom > 0 else None
    else:
        cache_hit_pct = None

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


def load_session_filter(session_ids: Sequence[str], session_file: str) -> Set[str]:
    allowed: Set[str] = {s.strip() for s in session_ids if s.strip()}
    if session_file:
        fp = Path(session_file)
        if not fp.is_file():
            raise FileNotFoundError(f"--session-file not found: {fp}")
        for line in fp.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                allowed.add(s)
    return allowed


def cmd_report(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    overrides = parse_col_maps(args.col_map)
    tz, tz_label = resolve_timezone(args.tz)
    session_filter = load_session_filter(args.session_id, args.session_file)

    trial_start = dt.datetime.strptime(args.trial_start, "%Y-%m-%d").replace(tzinfo=tz)
    baseline_start = trial_start - dt.timedelta(days=args.baseline_days)
    if args.trial_end:
        trial_end = dt.datetime.strptime(args.trial_end, "%Y-%m-%d").replace(tzinfo=tz) + dt.timedelta(days=1)
    else:
        trial_end = dt.datetime.now(tz) + dt.timedelta(days=1)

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
        raw_rows = conn.execute(sql).fetchall()

    baseline_rows: List[Dict[str, Any]] = []
    trial_rows: List[Dict[str, Any]] = []
    unparsed_ts = 0

    for tup in raw_rows:
        rec = dict(zip(select_roles, tup))
        ts = parse_timestamp(rec.get("timestamp"))
        if ts is None:
            unparsed_ts += 1
            continue
        ts_in_tz = ts.astimezone(tz)
        sid = str(rec.get("session_id") or f"day-{ts_in_tz.strftime('%Y%m%d')}")
        normalized = {
            "ts": ts,
            "session_id": sid,
            "model": str(rec.get("model") or "unknown"),
            "input_tokens": int(to_float(rec.get("input_tokens"))),
            "cache_read_tokens": int(to_float(rec.get("cache_read_tokens"))),
            "cache_write_tokens": int(to_float(rec.get("cache_write_tokens"))),
            "output_tokens": int(to_float(rec.get("output_tokens"))),
            "raw_total_tokens": int(to_float(rec.get("total_tokens"))),
            "cost": to_float(rec.get("cost")),
        }
        if baseline_start <= ts_in_tz < trial_start:
            baseline_rows.append(normalized)
        elif trial_start <= ts_in_tz < trial_end:
            if session_filter and sid not in session_filter:
                continue
            trial_rows.append(normalized)

    cache_mode, cache_note = resolve_cache_mode(baseline_rows + trial_rows, args.cache_mode)
    base = summarize_window(baseline_rows, tz, cache_mode)
    trial = summarize_window(trial_rows, tz, cache_mode)

    cost_col = mapping.get("cost")
    has_cost = cost_col is not None
    cost_unit, is_currency = detect_cost_unit(cost_col, args.cost_unit)
    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    unit_hdr = "USD" if is_currency else cost_unit
    budget_line = (
        f"- **Monthly Budget Cap:** `${args.budget:.2f}` (`${args.budget / 20.0:.2f}/workday` across 20 workdays)"
        if is_currency
        else f"- **Monthly Budget Cap (Reference):** `{args.budget:.2f}` *(WARNING: detected column `{cost_col}` is non-USD unit `{cost_unit}` — do NOT compare directly against a USD cap unless units match!)*"
    )

    lines = [
        "# Copilot API Telemetry Report (Baseline vs. Trial)",
        "",
        "> **LOCAL ONLY — Do not commit individual telemetry to shared Git.**",
        "",
        f"- **Generated (UTC):** `{generated_at}`",
        f"- **Source Table:** `{args.table}` (in-memory `?mode=ro` snapshot; zero temp files; zero prompt text accessed)",
        f"- **Timezone for Active-Day Bucketing:** `{tz_label}`",
        f"- **Baseline Window:** `{baseline_start.strftime('%Y-%m-%d')}` to `{(trial_start - dt.timedelta(days=1)).strftime('%Y-%m-%d')}` (`{args.baseline_days}` days)",
        f"- **Trial Window:** `{trial_start.strftime('%Y-%m-%d')}` to `{(trial_end - dt.timedelta(days=1)).strftime('%Y-%m-%d')}`"
        + (f" (filtered to `{len(session_filter)}` session ID(s))" if session_filter else " (all sessions in window)"),
        budget_line,
        f"- **Detected Cost Column & Unit:** `{cost_col or 'NONE (token-only mode)'}` (`{unit_hdr}`)"
        + (f" | **Unparsed Timestamp Rows:** `{unparsed_ts}`" if unparsed_ts else ""),
        f"- **Cache-Token Convention:** `{cache_mode}` ({cache_note})",
        "",
        "## 1. Baseline vs. Trial Summary",
        "",
        "| Metric | Historical Baseline | Trial Window | Delta |",
        "| :--- | ---: | ---: | ---: |",
        f"| API Calls | {base['calls']:,} | {trial['calls']:,} | {fmt_pct_delta(base['calls'], trial['calls'])} |",
        f"| Unique Sessions | {base['sessions']:,} | {trial['sessions']:,} | {fmt_pct_delta(base['sessions'], trial['sessions'])} |",
        f"| Active Workdays ({tz_label}) | {base['active_days']:,} | {trial['active_days']:,} | — |",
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
                f"| Total ({unit_hdr}) | {base['total_cost']:.4f} | {trial['total_cost']:.4f} | {fmt_pct_delta(base['total_cost'], trial['total_cost'])} |",
                f"| Mean / Session ({unit_hdr}) | {base['mean_cost_per_session']:.4f} | {trial['mean_cost_per_session']:.4f} | {fmt_pct_delta(base['mean_cost_per_session'], trial['mean_cost_per_session'])} |",
                f"| Median / Session ({unit_hdr}) | {base['median_cost_per_session']:.4f} | {trial['median_cost_per_session']:.4f} | {fmt_pct_delta(base['median_cost_per_session'], trial['median_cost_per_session'])} |",
                f"| Per Active Workday ({unit_hdr}) | {base['cost_per_active_day']:.4f} | {trial['cost_per_active_day']:.4f} | {fmt_pct_delta(base['cost_per_active_day'], trial['cost_per_active_day'])} |",
                f"| **Projected 20-Day Monthly Pace ({unit_hdr})** | **{base['projected_20d_cost']:.2f}** | **{trial['projected_20d_cost']:.2f}** | **{fmt_pct_delta(base['projected_20d_cost'], trial['projected_20d_cost'])}** |",
            ]
        )

    lines.extend(["", "## 2. Trial Model Mix", "", f"| Model | API Calls | Total Tokens | Total ({unit_hdr}) |", "| :--- | ---: | ---: | ---: |"])
    if trial["by_model"]:
        for m, stats in sorted(
            trial["by_model"].items(), key=lambda kv: (kv[1]["cost"], kv[1]["tokens"]), reverse=True
        ):
            lines.append(f"| `{m}` | {stats['calls']:,} | {stats['tokens']:,} | {stats['cost']:.4f} |")
    else:
        lines.append("| *(no trial rows yet)* | 0 | 0 | 0.0000 |")

    lines.extend(["", "## 3. Top 5 Highest-Spend Trial Sessions (Private Runaway-Loop Check)", "", f"| Session (Truncated) | API Calls | Total Tokens | Total ({unit_hdr}) | Model(s) |", "| :--- | ---: | ---: | ---: | :--- |"])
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
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(report)
        print(f"wrote {out_path} (baseline_calls={base['calls']}, trial_calls={trial['calls']}, unit={unit_hdr}, cache_mode={cache_mode})")
    else:
        print(report)
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only, zero-temp-copy analyzer for local Copilot session-store.db usage telemetry."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect table schema, column mappings, units, and latest numeric sanity row")
    p_ins.add_argument("--db", default=str(DEFAULT_COPILOT_DB), help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})")
    p_ins.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_ins.add_argument("--col-map", action="append", default=[], help="Override mapping: role=col")
    p_ins.add_argument("--cost-unit", default="", help="Explicit cost unit label (e.g., USD, credits, premium_requests)")

    p_rep = sub.add_parser("report", help="Generate private local Baseline vs. Trial Markdown telemetry report")
    p_rep.add_argument("--db", default=str(DEFAULT_COPILOT_DB), help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})")
    p_rep.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_rep.add_argument("--trial-start", required=True, help="Trial start date (YYYY-MM-DD in selected --tz)")
    p_rep.add_argument("--trial-end", default="", help="Optional trial end date (YYYY-MM-DD in selected --tz)")
    p_rep.add_argument("--baseline-days", type=int, default=14, help="Days before trial-start for baseline (default: 14)")
    p_rep.add_argument("--budget", type=float, default=100.0, help="Monthly cap in USD/credits (default: 100)")
    p_rep.add_argument("--tz", choices=("local", "utc"), default="local", help="Timezone for active-day bucketing (default: local)")
    p_rep.add_argument(
        "--cache-mode",
        choices=("auto", "included", "additive"),
        default="auto",
        help="Whether input_tokens already includes cache_read_tokens (default: auto)",
    )
    p_rep.add_argument("--cost-unit", default="", help="Explicit cost unit label (overrides auto-detection)")
    p_rep.add_argument("--session-id", action="append", default=[], help="Filter trial window to specific session ID(s) (repeatable)")
    p_rep.add_argument("--session-file", default="", help="File listing trial session IDs (one per line)")
    p_rep.add_argument("--col-map", action="append", default=[], help="Override mapping: role=col")
    p_rep.add_argument("--out", default="", help="Output Markdown path (omit for stdout; keep strictly local)")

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
