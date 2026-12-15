#!/usr/bin/env python3
"""Read-only, zero-temp-copy SQLite telemetry analyzer for local Copilot session-store.db.

Primary users: PyCharm + GitHub Copilot plugin and GitHub Copilot CLI (both populate
%USERPROFILE%\\.copilot\\session-store.db -> `assistant_usage_events` automatically).
Secondary users: standard VS Code Copilot Chat does NOT populate `assistant_usage_events`;
use the `Manual Spend (Fallback)` column in `trials/local/trial-log.md` with your corporate
Copilot billing/usage portal.

Safely reads `assistant_usage_events` using SQLite's native shared-read `?mode=ro`
`backup()` directly into `:memory:` (NEVER copying conversation DBs to %TEMP% and
NEVER mutating or locking live WAL/SHM files).

Privacy guarantee:
  - Queries ONLY metadata/numeric columns (timestamps, session IDs, turn indices,
    subagent metadata, model names, token counts, billing nano-AIU / costs / multipliers).
    Prompt/response text is NEVER read or emitted.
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

NANO_AIU_PER_AIC = 1_000_000_000.0
DEFAULT_USD_PER_AIC = 0.01

NANO_AIU_COST_CANDIDATES: Tuple[str, ...] = (
    "total_nano_aiu",
    "nano_aiu",
)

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
    "request_multiplier",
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
    "reasoning_tokens": (
        "reasoning_tokens",
        "thinking_tokens",
        "reasoning_output_tokens",
    ),
    "total_tokens": (
        "total_tokens",
        "token_count",
        "total_token_count",
    ),
    "cost": NANO_AIU_COST_CANDIDATES + CURRENCY_COST_CANDIDATES + UNIT_COST_CANDIDATES,
    "request_multiplier": (
        "request_multiplier",
        "billing_multiplier",
        "multiplier",
    ),
    "turn_index": (
        "turn_index",
        "turn_number",
        "turn_idx",
        "turn",
    ),
    "agent_id": (
        "agent_id",
        "subagent_id",
    ),
    "parent_tool_call_id": (
        "parent_tool_call_id",
        "parent_call_id",
    ),
}

# Explicit substring fallback candidates (prevents short tokens like "turn" or "ts"
# from accidentally matching unrelated columns like "return_code" or "events").
SUBSTRING_FALLBACK_CANDIDATES: Dict[str, Tuple[str, ...]] = {
    "timestamp": ("created_at", "timestamp", "event_time", "occurred_at"),
    "session_id": ("session_id", "conversation_id", "thread_id", "chat_id"),
    "model": ("model_id", "model_name", "model"),
    "input_tokens": ("input_tokens", "prompt_tokens", "input_token_count"),
    "cache_read_tokens": ("cache_read_tokens", "cached_input_tokens", "cache_read_input_tokens", "cached_tokens"),
    "cache_write_tokens": ("cache_write_tokens", "cache_creation_input_tokens", "cache_creation_tokens"),
    "output_tokens": ("output_tokens", "completion_tokens", "output_token_count"),
    "reasoning_tokens": ("reasoning_tokens", "thinking_tokens"),
    "total_tokens": ("total_tokens", "total_token_count"),
    "cost": ("total_nano_aiu", "nano_aiu", "total_cost_usd", "cost_usd", "estimated_cost_usd", "price_usd", "total_cost"),
    "request_multiplier": ("request_multiplier", "billing_multiplier"),
    "turn_index": ("turn_index", "turn_number", "turn_idx"),
    "agent_id": ("agent_id", "subagent_id"),
    "parent_tool_call_id": ("parent_tool_call_id", "parent_call_id"),
}

# Substring exclusions to prevent partial/component columns from hijacking roles
SUBSTRING_EXCLUSIONS: Dict[str, Tuple[str, ...]] = {
    "cost": ("input_cost", "output_cost", "cache_cost", "cached_cost", "prompt_cost", "reasoning_cost"),
    "session_id": ("parent_session",),
}

MAIN_THREAD_AGENT_LABELS: Set[str] = {
    "",
    "main",
    "root",
    "default",
    "primary",
    "chat",
    "copilot",
    "copilot-chat",
    "copilot-agent",
    "ask",
    "edit",
    "agent",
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
            f"Note: PyCharm Copilot & Copilot CLI populate {DEFAULT_COPILOT_DB}. "
            "Standard VS Code Copilot Chat does not populate assistant_usage_events — "
            "pass --db <path> if your DB is elsewhere, or use Manual Spend (Fallback) in trials/local/trial-log.md."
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
            for cand in SUBSTRING_FALLBACK_CANDIDATES.get(role, ()):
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


def detect_cost_spec(
    cost_col: Optional[str],
    explicit_unit: str,
    usd_per_aic: float = DEFAULT_USD_PER_AIC,
) -> Dict[str, Any]:
    """Return billing unit metadata for primary cost column.

    Kinds:
      - `nano_aiu`: `total_nano_aiu` scaled by 1e-9 -> AIC, plus Est. USD via `usd_per_aic`.
      - `usd`: direct currency USD column (e.g., `total_cost_usd`).
      - `unit`: non-USD unit (e.g., `multiplier`, `premium_requests`, `credits`).
      - `none`: token-only mode (no billing column found).
    """
    if not cost_col:
        return {
            "kind": "none",
            "unit_label": "none",
            "scale": 1.0,
            "usd_comparable": False,
            "usd_per_aic": usd_per_aic,
        }

    lc = cost_col.lower()
    exp = explicit_unit.strip()

    if lc in NANO_AIU_COST_CANDIDATES or "nano_aiu" in lc:
        if exp and exp.upper() not in {"AIC", "AIU", "NANO_AIU"}:
            is_curr = exp.upper() in {"USD", "$", "DOLLARS"}
            return {
                "kind": "usd" if is_curr else "unit",
                "unit_label": "USD" if is_curr else exp,
                "scale": (usd_per_aic / NANO_AIU_PER_AIC) if is_curr else (1.0 / NANO_AIU_PER_AIC),
                "usd_comparable": is_curr,
                "usd_per_aic": usd_per_aic,
            }
        return {
            "kind": "nano_aiu",
            "unit_label": "AIC",
            "scale": 1.0 / NANO_AIU_PER_AIC,
            "usd_comparable": usd_per_aic > 0,
            "usd_per_aic": usd_per_aic,
        }

    if exp:
        is_curr = exp.upper() in {"USD", "$", "DOLLARS"}
        return {
            "kind": "usd" if is_curr else "unit",
            "unit_label": "USD" if is_curr else exp,
            "scale": 1.0,
            "usd_comparable": is_curr,
            "usd_per_aic": usd_per_aic,
        }

    if lc in CURRENCY_COST_CANDIDATES or "usd" in lc or "dollar" in lc or "price" in lc:
        return {
            "kind": "usd",
            "unit_label": "USD",
            "scale": 1.0,
            "usd_comparable": True,
            "usd_per_aic": usd_per_aic,
        }
    if lc in UNIT_COST_CANDIDATES:
        return {
            "kind": "unit",
            "unit_label": lc,
            "scale": 1.0,
            "usd_comparable": False,
            "usd_per_aic": usd_per_aic,
        }
    return {
        "kind": "unit",
        "unit_label": lc,
        "scale": 1.0,
        "usd_comparable": False,
        "usd_per_aic": usd_per_aic,
    }


def detect_cost_unit(
    cost_col: Optional[str],
    explicit_unit: str,
    usd_per_aic: float = DEFAULT_USD_PER_AIC,
) -> Tuple[str, bool]:
    """Return (unit_label, is_currency_usd_comparable)."""
    spec = detect_cost_spec(cost_col, explicit_unit, usd_per_aic)
    return str(spec["unit_label"]), bool(spec["usd_comparable"])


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


def to_optional_int(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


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
    included_like = sum(
        1 for r in cached_rows if r["input_tokens"] >= r["cache_read_tokens"] and r["input_tokens"] > 0
    )
    if included_like / len(cached_rows) >= 0.8:
        return "included", "auto-detected (input_tokens includes cache_read_tokens)"
    return "additive", "auto-detected (input_tokens excludes cache_read_tokens)"


def fmt_usd_rate(rate: float) -> str:
    """Format a USD/AIC rate with >=2 and up to 6 decimals without rounding away precision."""
    s = f"{rate:.6f}".rstrip("0")
    if "." not in s:
        return f"{rate:.2f}"
    int_part, frac_part = s.split(".", 1)
    if len(frac_part) < 2:
        frac_part = frac_part.ljust(2, "0")
    return f"{int_part}.{frac_part}"


def is_subagent_row(
    row: Dict[str, Any],
    has_parent_tool_call_col: bool = True,
    has_null_or_main_agent: bool = True,
) -> bool:
    """Identify subagent calls conservatively.

    When `parent_tool_call_id` exists in the schema, classify subagents strictly via
    non-empty `parent_tool_call_id` or an explicit `subagent` token in `agent_id`
    (so main-thread custom IDE agent IDs like `ide-chat-v2` are never misclassified).
    Only fall back to sparse non-main `agent_id` when the schema lacks `parent_tool_call_id`.
    """
    if row.get("parent_tool_call_id"):
        return True
    aid = str(row.get("agent_id") or "").strip()
    if not aid:
        return False
    low = aid.lower()
    if "subagent" in low or "sub-agent" in low or "sub_agent" in low:
        return True
    if (not has_parent_tool_call_col) and (low not in MAIN_THREAD_AGENT_LABELS) and has_null_or_main_agent:
        return True
    return False


def cmd_inspect(args: argparse.Namespace) -> int:
    if args.usd_per_aic < 0:
        print("error: --usd-per-aic must be >= 0", file=sys.stderr)
        return 2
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
            print(
                f"WARNING: table '{args.table}' not found! "
                "(Note: VS Code's own globalStorage session-store.db lacks assistant_usage_events; "
                "PyCharm Copilot and Copilot CLI write to %USERPROFILE%\\.copilot\\session-store.db.)",
                file=sys.stderr,
            )
            return 1
        cols = get_table_columns(conn, args.table)
        mapping = auto_map_columns(cols, overrides)
        cost_spec = detect_cost_spec(mapping.get("cost"), args.cost_unit, args.usd_per_aic)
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
                if cost_spec["kind"] == "nano_aiu":
                    rate_str = (
                        f", est_usd_rate=${fmt_usd_rate(args.usd_per_aic)}/AIC"
                        if args.usd_per_aic > 0
                        else ", est_usd=disabled (--usd-per-aic 0)"
                    )
                    extra = (
                        f" [unit=AIC (1e9 nano_aiu = 1 AIC){rate_str}, "
                        f"usd_comparable={cost_spec['usd_comparable']}]"
                    )
                else:
                    extra = (
                        f" [unit={cost_spec['unit_label']}, "
                        f"usd_comparable={cost_spec['usd_comparable']}]"
                    )
            elif role == "request_multiplier" and actual and actual == mapping.get("cost"):
                extra = " [same as primary cost column]"
            elif role == "request_multiplier" and actual:
                extra = " [secondary metadata]"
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
        safe_roles = [
            r
            for r in (
                "timestamp",
                "model",
                "turn_index",
                "agent_id",
                "parent_tool_call_id",
                "input_tokens",
                "cache_read_tokens",
                "output_tokens",
                "reasoning_tokens",
                "total_tokens",
                "cost",
                "request_multiplier",
            )
            if mapping.get(r) and not (r == "request_multiplier" and mapping.get(r) == mapping.get("cost"))
        ]
        # Avoid duplicate SQL column aliases when request_multiplier == cost
        if safe_roles and row_count > 0:
            order_clause = f" ORDER BY {quote_ident(ts_col)} DESC" if ts_col else ""
            sel = ", ".join(f"{quote_ident(mapping[r])} AS {quote_ident(r)}" for r in safe_roles)
            sample = conn.execute(
                f"SELECT {sel} FROM {quote_ident(args.table)}{order_clause} LIMIT 1"
            ).fetchone()
            if sample:
                print("\nLatest row (numeric/metadata-only sanity sample — zero prompt text accessed):")
                for role, val in zip(safe_roles, sample):
                    if role == "cost" and cost_spec["kind"] == "nano_aiu" and val is not None:
                        aic = to_float(val) * cost_spec["scale"]
                        if args.usd_per_aic > 0:
                            est_usd = aic * args.usd_per_aic
                            print(
                                f"  - {role}: {val} (= {aic:.4f} AIC / "
                                f"~${est_usd:.4f} Est. USD @ ${fmt_usd_rate(args.usd_per_aic)}/AIC)"
                            )
                        else:
                            print(f"  - {role}: {val} (= {aic:.4f} AIC)")
                    else:
                        print(f"  - {role}: {val}")

        print("\nDay-1 Empirical Coverage Check (Mandatory Before Task 1):")
        print("  1. Note the row count above.")
        print("  2. Primary (PyCharm Copilot / Copilot CLI): run 1 short Ask-mode turn, then re-run `inspect` and verify row count incremented by +1.")
        print("  3. Secondary (VS Code Copilot Chat): standard VS Code Chat does NOT populate `assistant_usage_events` — log spend from your corporate Copilot billing portal in `Manual Spend (Fallback)` in `trials/local/trial-log.md`.")
    return 0


def summarize_window(
    rows: Sequence[Dict[str, Any]],
    tz: dt.tzinfo,
    cache_mode: str,
    zero_based_turns: bool = True,
    has_parent_tool_call_col: bool = True,
    has_null_or_main_agent: bool = True,
) -> Dict[str, Any]:
    calls = len(rows)
    if calls == 0:
        return {
            "calls": 0,
            "sessions": 0,
            "active_days": 0,
            "input_tokens": 0,
            "cache_read_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "reasoning_pct_of_total": None,
            "total_tokens": 0,
            "cache_hit_pct": None,
            "total_cost": 0.0,
            "total_request_multiplier": 0.0,
            "mean_cost_per_session": 0.0,
            "median_cost_per_session": 0.0,
            "cost_per_active_day": 0.0,
            "projected_20d_cost": 0.0,
            "median_turns_per_session": None,
            "max_turns_per_session": None,
            "sessions_over_15_turns": 0,
            "subagent_calls": 0,
            "main_calls": 0,
            "subagent_cost": 0.0,
            "main_cost": 0.0,
            "subagent_tokens": 0,
            "main_tokens": 0,
            "subagent_call_pct": None,
            "subagent_spend_pct": None,
            "subagent_share_basis": None,
            "by_model": {},
            "top_sessions": [],
        }

    days: Set[str] = set()
    by_session: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "calls": 0,
            "tokens": 0,
            "cost": 0.0,
            "request_multiplier": 0.0,
            "turn_indices": set(),
            "models": set(),
        }
    )
    by_model: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens": 0, "cost": 0.0, "request_multiplier": 0.0}
    )

    in_tok = 0
    cache_tok = 0
    cw_tok = 0
    out_tok = 0
    reas_tok = 0
    tot_tok = 0
    tot_cost = 0.0
    tot_rm = 0.0

    sub_calls = 0
    main_calls = 0
    sub_cost = 0.0
    main_cost = 0.0
    sub_tok = 0
    main_tok = 0

    for r in rows:
        local_day = r["ts"].astimezone(tz).strftime("%Y-%m-%d")
        days.add(local_day)
        r_in = r["input_tokens"]
        r_cache = r["cache_read_tokens"]
        r_cw = r["cache_write_tokens"]
        r_out = r["output_tokens"]
        r_reas = r["reasoning_tokens"]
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
        reas_tok += r_reas
        tot_tok += r_tot
        tot_cost += r["cost"]
        tot_rm += r["request_multiplier"]

        if is_subagent_row(r, has_parent_tool_call_col, has_null_or_main_agent):
            sub_calls += 1
            sub_cost += r["cost"]
            sub_tok += r_tot
        else:
            main_calls += 1
            main_cost += r["cost"]
            main_tok += r_tot

        sid = r["session_id"]
        by_session[sid]["calls"] += 1
        by_session[sid]["tokens"] += r_tot
        by_session[sid]["cost"] += r["cost"]
        by_session[sid]["request_multiplier"] += r["request_multiplier"]
        if r["turn_index"] is not None and r["turn_index"] >= 0:
            by_session[sid]["turn_indices"].add(r["turn_index"])
        by_session[sid]["models"].add(r["model"])

        m = r["model"]
        by_model[m]["calls"] += 1
        by_model[m]["tokens"] += r_tot
        by_model[m]["cost"] += r["cost"]
        by_model[m]["request_multiplier"] += r["request_multiplier"]

    sess_costs = [v["cost"] for v in by_session.values()]
    active_days = len(days)
    cost_per_day = tot_cost / active_days if active_days else 0.0

    # Turn-depth rollover metrics per session
    session_turns_map: Dict[str, Optional[int]] = {}
    turn_counts: List[int] = []
    for sid, v in by_session.items():
        t_idx = v["turn_indices"]
        if t_idx:
            depth = max(len(t_idx), max(t_idx) + (1 if zero_based_turns else 0))
            session_turns_map[sid] = depth
            turn_counts.append(depth)
        else:
            session_turns_map[sid] = None

    median_turns: Optional[float] = statistics.median(turn_counts) if turn_counts else None
    max_turns: Optional[int] = max(turn_counts) if turn_counts else None
    over_15 = sum(1 for t in turn_counts if t > 15)

    if cache_tok > 0:
        if cache_mode == "included":
            denom = in_tok
        else:
            denom = in_tok + cache_tok
        cache_hit_pct: Optional[float] = min(100.0, (100.0 * cache_tok / denom)) if denom > 0 else None
    else:
        cache_hit_pct = None

    reas_pct: Optional[float] = (100.0 * reas_tok / tot_tok) if (tot_tok > 0 and reas_tok > 0) else (0.0 if tot_tok > 0 else None)
    sub_call_pct: Optional[float] = (100.0 * sub_calls / calls) if calls > 0 else None
    if tot_cost > 0:
        sub_spend_pct: Optional[float] = 100.0 * sub_cost / tot_cost
        sub_share_basis: Optional[str] = "spend"
    elif tot_tok > 0:
        sub_spend_pct = 100.0 * sub_tok / tot_tok
        sub_share_basis = "tokens"
    else:
        sub_spend_pct = None
        sub_share_basis = None

    top_sessions = sorted(
        (
            {
                "session": (sid[:10] + "..." if len(sid) > 13 else sid),
                "calls": v["calls"],
                "turns": session_turns_map[sid],
                "tokens": v["tokens"],
                "cost": v["cost"],
                "request_multiplier": v["request_multiplier"],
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
        "reasoning_tokens": reas_tok,
        "reasoning_pct_of_total": reas_pct,
        "total_tokens": tot_tok,
        "cache_hit_pct": cache_hit_pct,
        "total_cost": tot_cost,
        "total_request_multiplier": tot_rm,
        "mean_cost_per_session": statistics.mean(sess_costs) if sess_costs else 0.0,
        "median_cost_per_session": statistics.median(sess_costs) if sess_costs else 0.0,
        "cost_per_active_day": cost_per_day,
        "projected_20d_cost": cost_per_day * 20.0,
        "median_turns_per_session": median_turns,
        "max_turns_per_session": max_turns,
        "sessions_over_15_turns": over_15,
        "subagent_calls": sub_calls,
        "main_calls": main_calls,
        "subagent_cost": sub_cost,
        "main_cost": main_cost,
        "subagent_tokens": sub_tok,
        "main_tokens": main_tok,
        "subagent_call_pct": sub_call_pct,
        "subagent_spend_pct": sub_spend_pct,
        "subagent_share_basis": sub_share_basis,
        "by_model": dict(by_model),
        "top_sessions": top_sessions,
    }


def fmt_pct_delta(base: float, trial: float) -> str:
    if base <= 0:
        return "n/a"
    delta = ((trial - base) / base) * 100.0
    sign = "+" if delta > 0 else ""
    return f"{sign}{delta:.1f}%"


def fmt_turns(median_t: Optional[float], max_t: Optional[int], over_15: int) -> str:
    if median_t is None or max_t is None:
        return "n/a"
    med_str = f"{median_t:.1f}" if median_t % 1 else f"{int(median_t)}"
    suffix = f" ({over_15} >15t)" if over_15 > 0 else ""
    return f"{med_str} / {max_t}{suffix}"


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
    if args.usd_per_aic < 0:
        print("error: --usd-per-aic must be >= 0", file=sys.stderr)
        return 2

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

        cost_col = mapping.get("cost")
        cost_spec = detect_cost_spec(cost_col, args.cost_unit, args.usd_per_aic)
        cost_scale = float(cost_spec["scale"])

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
        raw_parent = rec.get("parent_tool_call_id")
        raw_agent = rec.get("agent_id")
        normalized = {
            "ts": ts,
            "session_id": sid,
            "model": str(rec.get("model") or "unknown"),
            "input_tokens": int(to_float(rec.get("input_tokens"))),
            "cache_read_tokens": int(to_float(rec.get("cache_read_tokens"))),
            "cache_write_tokens": int(to_float(rec.get("cache_write_tokens"))),
            "output_tokens": int(to_float(rec.get("output_tokens"))),
            "reasoning_tokens": int(to_float(rec.get("reasoning_tokens"))),
            "raw_total_tokens": int(to_float(rec.get("total_tokens"))),
            "cost": to_float(rec.get("cost")) * cost_scale,
            "request_multiplier": to_float(rec.get("request_multiplier")),
            "turn_index": to_optional_int(rec.get("turn_index")),
            "agent_id": str(raw_agent).strip() if raw_agent is not None else "",
            "parent_tool_call_id": str(raw_parent).strip() if raw_parent is not None else "",
        }
        if baseline_start <= ts_in_tz < trial_start:
            baseline_rows.append(normalized)
        elif trial_start <= ts_in_tz < trial_end:
            if session_filter and sid not in session_filter:
                continue
            trial_rows.append(normalized)

    all_window_rows = baseline_rows + trial_rows
    cache_mode, cache_note = resolve_cache_mode(all_window_rows, args.cache_mode)

    all_turns = [r["turn_index"] for r in all_window_rows if r["turn_index"] is not None and r["turn_index"] >= 0]
    zero_based_turns = (min(all_turns) == 0) if all_turns else True
    has_parent_tool_call_col = mapping.get("parent_tool_call_id") is not None
    has_null_or_main_agent = any(
        (not r["agent_id"]) or (r["agent_id"].lower() in MAIN_THREAD_AGENT_LABELS)
        for r in all_window_rows
    )

    base = summarize_window(
        baseline_rows, tz, cache_mode, zero_based_turns, has_parent_tool_call_col, has_null_or_main_agent
    )
    trial = summarize_window(
        trial_rows, tz, cache_mode, zero_based_turns, has_parent_tool_call_col, has_null_or_main_agent
    )

    has_cost = cost_col is not None
    cost_kind = str(cost_spec["kind"])
    unit_hdr = str(cost_spec["unit_label"])
    is_currency = bool(cost_spec["usd_comparable"])
    show_aic_usd = cost_kind == "nano_aiu" and args.usd_per_aic > 0
    usd_rate = args.usd_per_aic

    has_reasoning = mapping.get("reasoning_tokens") is not None
    has_turns = mapping.get("turn_index") is not None
    has_subagent_cols = (
        mapping.get("parent_tool_call_id") is not None or mapping.get("agent_id") is not None
    )
    rm_col = mapping.get("request_multiplier")
    has_secondary_rm = rm_col is not None and rm_col != cost_col

    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rate_fmt = fmt_usd_rate(usd_rate)
    if cost_kind == "nano_aiu" and show_aic_usd:
        equiv_aic = args.budget / usd_rate
        budget_line = (
            f"- **Monthly Budget Cap:** `${args.budget:.2f}` (`${args.budget / 20.0:.2f}/workday` "
            f"across 20 workdays; `~{equiv_aic:,.1f} AIC` @ `${rate_fmt}/AIC`)"
        )
        cost_meta = f"`{cost_col}` (`AIC` + `Est. USD` @ `${rate_fmt}/AIC`)"
    elif cost_kind == "nano_aiu":
        budget_line = (
            f"- **Monthly Budget Cap (Reference):** `{args.budget:.2f}` "
            "*(Est. USD conversion disabled via `--usd-per-aic 0`; reporting raw AIC only.)*"
        )
        cost_meta = f"`{cost_col}` (`AIC`)"
    elif is_currency:
        budget_line = (
            f"- **Monthly Budget Cap:** `${args.budget:.2f}` (`${args.budget / 20.0:.2f}/workday` across 20 workdays)"
        )
        cost_meta = f"`{cost_col}` (`{unit_hdr}`)"
    else:
        budget_line = (
            f"- **Monthly Budget Cap (Reference):** `{args.budget:.2f}` "
            f"*(WARNING: detected column `{cost_col}` is non-USD unit `{unit_hdr}` — do NOT compare directly against a USD cap unless units match!)*"
        )
        cost_meta = f"`{cost_col or 'NONE (token-only mode)'}` (`{unit_hdr}`)"

    if has_secondary_rm:
        cost_meta += f" | **Secondary Billing Metadata:** `{rm_col}`"
    if unparsed_ts:
        cost_meta += f" | **Unparsed Timestamp Rows:** `{unparsed_ts}`"

    lines = [
        "# Copilot API Telemetry Report (Baseline vs. Trial)",
        "",
        "> **LOCAL ONLY — Do not commit individual telemetry to shared Git.**",
        "",
        f"- **Generated (UTC):** `{generated_at}`",
        f"- **Source Table:** `{args.table}` (in-memory `?mode=ro` snapshot; zero temp files; zero prompt text accessed; populated by **PyCharm Copilot & Copilot CLI** — VS Code Chat users use `Manual Spend (Fallback)`)",
        f"- **Timezone for Active-Day Bucketing:** `{tz_label}`",
        f"- **Baseline Window:** `{baseline_start.strftime('%Y-%m-%d')}` to `{(trial_start - dt.timedelta(days=1)).strftime('%Y-%m-%d')}` (`{args.baseline_days}` days)",
        f"- **Trial Window:** `{trial_start.strftime('%Y-%m-%d')}` to `{(trial_end - dt.timedelta(days=1)).strftime('%Y-%m-%d')}`"
        + (f" (filtered to `{len(session_filter)}` session ID(s))" if session_filter else " (all sessions in window)"),
        budget_line,
        f"- **Detected Cost Column & Unit:** {cost_meta}",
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

    if has_reasoning:
        b_rp = f" ({base['reasoning_pct_of_total']:.1f}% of total)" if base["reasoning_pct_of_total"] is not None else ""
        t_rp = f" ({trial['reasoning_pct_of_total']:.1f}% of total)" if trial["reasoning_pct_of_total"] is not None else ""
        lines.append(
            f"| Reasoning Tokens | {base['reasoning_tokens']:,}{b_rp} | "
            f"{trial['reasoning_tokens']:,}{t_rp} | "
            f"{fmt_pct_delta(base['reasoning_tokens'], trial['reasoning_tokens'])} |"
        )

    if has_turns:
        b_t = fmt_turns(base["median_turns_per_session"], base["max_turns_per_session"], base["sessions_over_15_turns"])
        t_t = fmt_turns(trial["median_turns_per_session"], trial["max_turns_per_session"], trial["sessions_over_15_turns"])
        lines.append(f"| Median / Max Turns per Session (Rollover Check) | {b_t} | {t_t} | — |")

    if has_subagent_cols:
        b_sc = f"{base['subagent_calls']:,} ({base['subagent_call_pct']:.1f}%)" if base["subagent_call_pct"] is not None else "n/a"
        t_sc = f"{trial['subagent_calls']:,} ({trial['subagent_call_pct']:.1f}%)" if trial["subagent_call_pct"] is not None else "n/a"
        bases_used = {b for b in (base["subagent_share_basis"], trial["subagent_share_basis"]) if b is not None}
        if bases_used == {"spend"}:
            spend_basis = "Spend"
        elif bases_used == {"tokens"}:
            spend_basis = "Token"
        elif not bases_used:
            spend_basis = "Spend" if has_cost else "Token"
        else:
            spend_basis = "Spend/Token"
        mixed_basis = len(bases_used) > 1
        b_tag = f" ({base['subagent_share_basis']})" if mixed_basis and base["subagent_share_basis"] else ""
        t_tag = f" ({trial['subagent_share_basis']})" if mixed_basis and trial["subagent_share_basis"] else ""
        b_ss = (
            f"{base['subagent_spend_pct']:.1f}% subagent / {100.0 - base['subagent_spend_pct']:.1f}% main{b_tag}"
            if base["subagent_spend_pct"] is not None
            else "n/a"
        )
        t_ss = (
            f"{trial['subagent_spend_pct']:.1f}% subagent / {100.0 - trial['subagent_spend_pct']:.1f}% main{t_tag}"
            if trial["subagent_spend_pct"] is not None
            else "n/a"
        )
        lines.append(f"| Subagent Calls (% of Calls) | {b_sc} | {t_sc} | — |")
        lines.append(f"| Subagent vs. Main-Thread {spend_basis} Share | {b_ss} | {t_ss} | — |")

    if has_cost:
        if show_aic_usd:
            lines.extend(
                [
                    f"| Total Billing (AIC) | {base['total_cost']:.4f} | {trial['total_cost']:.4f} | {fmt_pct_delta(base['total_cost'], trial['total_cost'])} |",
                    f"| Total Est. USD (@ ${rate_fmt}/AIC) | ${base['total_cost'] * usd_rate:.4f} | ${trial['total_cost'] * usd_rate:.4f} | {fmt_pct_delta(base['total_cost'], trial['total_cost'])} |",
                    f"| Mean / Session (AIC / Est. USD) | {base['mean_cost_per_session']:.4f} (${base['mean_cost_per_session'] * usd_rate:.4f}) | {trial['mean_cost_per_session']:.4f} (${trial['mean_cost_per_session'] * usd_rate:.4f}) | {fmt_pct_delta(base['mean_cost_per_session'], trial['mean_cost_per_session'])} |",
                    f"| Median / Session (AIC / Est. USD) | {base['median_cost_per_session']:.4f} (${base['median_cost_per_session'] * usd_rate:.4f}) | {trial['median_cost_per_session']:.4f} (${trial['median_cost_per_session'] * usd_rate:.4f}) | {fmt_pct_delta(base['median_cost_per_session'], trial['median_cost_per_session'])} |",
                    f"| Per Active Workday (AIC / Est. USD) | {base['cost_per_active_day']:.4f} (${base['cost_per_active_day'] * usd_rate:.4f}) | {trial['cost_per_active_day']:.4f} (${trial['cost_per_active_day'] * usd_rate:.4f}) | {fmt_pct_delta(base['cost_per_active_day'], trial['cost_per_active_day'])} |",
                    f"| **Projected 20-Day Monthly Pace (AIC / Est. USD)** | **{base['projected_20d_cost']:.2f} AIC (${base['projected_20d_cost'] * usd_rate:.2f})** | **{trial['projected_20d_cost']:.2f} AIC (${trial['projected_20d_cost'] * usd_rate:.2f})** | **{fmt_pct_delta(base['projected_20d_cost'], trial['projected_20d_cost'])}** |",
                ]
            )
        else:
            lines.extend(
                [
                    f"| Total ({unit_hdr}) | {base['total_cost']:.4f} | {trial['total_cost']:.4f} | {fmt_pct_delta(base['total_cost'], trial['total_cost'])} |",
                    f"| Mean / Session ({unit_hdr}) | {base['mean_cost_per_session']:.4f} | {trial['mean_cost_per_session']:.4f} | {fmt_pct_delta(base['mean_cost_per_session'], trial['mean_cost_per_session'])} |",
                    f"| Median / Session ({unit_hdr}) | {base['median_cost_per_session']:.4f} | {trial['median_cost_per_session']:.4f} | {fmt_pct_delta(base['median_cost_per_session'], trial['median_cost_per_session'])} |",
                    f"| Per Active Workday ({unit_hdr}) | {base['cost_per_active_day']:.4f} | {trial['cost_per_active_day']:.4f} | {fmt_pct_delta(base['cost_per_active_day'], trial['cost_per_active_day'])} |",
                    f"| **Projected 20-Day Monthly Pace ({unit_hdr})** | **{base['projected_20d_cost']:.2f}** | **{trial['projected_20d_cost']:.2f}** | **{fmt_pct_delta(base['projected_20d_cost'], trial['projected_20d_cost'])}** |",
                ]
            )

    if has_secondary_rm:
        lines.append(
            f"| Total Request Multiplier (Secondary Metadata) | {base['total_request_multiplier']:.2f} | "
            f"{trial['total_request_multiplier']:.2f} | "
            f"{fmt_pct_delta(base['total_request_multiplier'], trial['total_request_multiplier'])} |"
        )

    # Section 2: Trial Model Mix
    if show_aic_usd:
        m_hdr = "| Model | API Calls | Total Tokens | Total (AIC) | Est. USD |" + (" Req. Mult. |" if has_secondary_rm else "")
        m_sep = "| :--- | ---: | ---: | ---: | ---: |" + (" ---: |" if has_secondary_rm else "")
    else:
        m_hdr = f"| Model | API Calls | Total Tokens | Total ({unit_hdr}) |" + (" Req. Mult. |" if has_secondary_rm else "")
        m_sep = "| :--- | ---: | ---: | ---: |" + (" ---: |" if has_secondary_rm else "")
    lines.extend(["", "## 2. Trial Model Mix", "", m_hdr, m_sep])
    if trial["by_model"]:
        for m, stats in sorted(
            trial["by_model"].items(), key=lambda kv: (kv[1]["cost"], kv[1]["tokens"]), reverse=True
        ):
            rm_cell = f" {stats['request_multiplier']:.2f} |" if has_secondary_rm else ""
            if show_aic_usd:
                lines.append(
                    f"| `{m}` | {stats['calls']:,} | {stats['tokens']:,} | "
                    f"{stats['cost']:.4f} | ${stats['cost'] * usd_rate:.4f} |{rm_cell}"
                )
            else:
                lines.append(
                    f"| `{m}` | {stats['calls']:,} | {stats['tokens']:,} | {stats['cost']:.4f} |{rm_cell}"
                )
    else:
        empty_tail = " 0.00 |" if has_secondary_rm else ""
        if show_aic_usd:
            lines.append(f"| *(no trial rows yet)* | 0 | 0 | 0.0000 | $0.0000 |{empty_tail}")
        else:
            lines.append(f"| *(no trial rows yet)* | 0 | 0 | 0.0000 |{empty_tail}")

    # Section 3: Top 5 Highest-Spend Trial Sessions
    t_hdr_col = " Turns |" if has_turns else ""
    t_sep_col = " ---: |" if has_turns else ""
    if show_aic_usd:
        s_hdr = f"| Session (Truncated) | API Calls |{t_hdr_col} Total Tokens | Total (AIC) | Est. USD | Model(s) |"
        s_sep = f"| :--- | ---: |{t_sep_col} ---: | ---: | ---: | :--- |"
    else:
        s_hdr = f"| Session (Truncated) | API Calls |{t_hdr_col} Total Tokens | Total ({unit_hdr}) | Model(s) |"
        s_sep = f"| :--- | ---: |{t_sep_col} ---: | ---: | :--- |"
    lines.extend(["", "## 3. Top 5 Highest-Spend Trial Sessions (Private Runaway-Loop Check)", "", s_hdr, s_sep])
    if trial["top_sessions"]:
        for s in trial["top_sessions"]:
            turns_cell = f" {s['turns'] if s['turns'] is not None else 'n/a'} |" if has_turns else ""
            if show_aic_usd:
                lines.append(
                    f"| `{s['session']}` | {s['calls']:,} |{turns_cell} {s['tokens']:,} | "
                    f"{s['cost']:.4f} | ${s['cost'] * usd_rate:.4f} | `{s['models']}` |"
                )
            else:
                lines.append(
                    f"| `{s['session']}` | {s['calls']:,} |{turns_cell} {s['tokens']:,} | "
                    f"{s['cost']:.4f} | `{s['models']}` |"
                )
    else:
        turns_empty = " — |" if has_turns else ""
        if show_aic_usd:
            lines.append(f"| *(no trial sessions yet)* | 0 |{turns_empty} 0 | 0.0000 | $0.0000 | — |")
        else:
            lines.append(f"| *(no trial sessions yet)* | 0 |{turns_empty} 0 | 0.0000 | — |")

    report = "\n".join(lines) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(report)
        unit_desc = f"AIC+EstUSD@${rate_fmt}" if show_aic_usd else unit_hdr
        print(
            f"wrote {out_path} (baseline_calls={base['calls']}, trial_calls={trial['calls']}, "
            f"unit={unit_desc}, cache_mode={cache_mode})"
        )
    else:
        print(report)
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only, zero-temp-copy analyzer for local Copilot session-store.db usage telemetry (PyCharm Copilot & Copilot CLI primary)."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect table schema, column mappings, units, and latest numeric sanity row")
    p_ins.add_argument("--db", default=str(DEFAULT_COPILOT_DB), help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})")
    p_ins.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_ins.add_argument("--col-map", action="append", default=[], help="Override mapping: role=col")
    p_ins.add_argument("--cost-unit", default="", help="Explicit cost unit label (e.g., AIC, USD, credits, request_multiplier)")
    p_ins.add_argument(
        "--usd-per-aic",
        type=float,
        default=DEFAULT_USD_PER_AIC,
        help=f"Estimated USD per AIC when converting total_nano_aiu (default: {DEFAULT_USD_PER_AIC}; pass 0 for AIC only)",
    )

    p_rep = sub.add_parser("report", help="Generate private local Baseline vs. Trial Markdown telemetry report")
    p_rep.add_argument("--db", default=str(DEFAULT_COPILOT_DB), help=f"Path to session-store.db (default: {DEFAULT_COPILOT_DB})")
    p_rep.add_argument("--table", default="assistant_usage_events", help="Usage table name")
    p_rep.add_argument("--trial-start", required=True, help="Trial start date (YYYY-MM-DD in selected --tz)")
    p_rep.add_argument("--trial-end", default="", help="Optional trial end date (YYYY-MM-DD in selected --tz)")
    p_rep.add_argument("--baseline-days", type=int, default=14, help="Days before trial-start for baseline (default: 14)")
    p_rep.add_argument("--budget", type=float, default=100.0, help="Monthly cap in USD/credits (default: 100)")
    p_rep.add_argument(
        "--usd-per-aic",
        type=float,
        default=DEFAULT_USD_PER_AIC,
        help=f"Estimated USD per AIC when converting total_nano_aiu (default: {DEFAULT_USD_PER_AIC}; pass 0 for AIC only)",
    )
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
