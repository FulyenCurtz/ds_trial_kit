# NEGATIVE_KNOWLEDGE.md — Known Data Traps & Dead Ends

> **Rule:** Keep this file `<= 1` page (~25 bullets). Include only **non-inferable traps** a sharp senior DS would still get burned by on Try #1.
> - **Permanent traps** carry no tag (update only when schema/warehouse reality changes).
> - **Temporary workarounds** MUST carry a checkable expiry tag: `<!--perishable: YYYY-MM-DD | expiry: <condition>-->`. Once resolved, move them to `.trial-kit/archive/negative-knowledge-archive.md` (never loaded into chat) so stale rules do not pay a per-turn token tax.

---

## Warehouse, Timezone & Grain Traps
- `[EXAMPLE — replace on Day 1]` **`users.signup_ts` vs. `orders.created_at`:** `signup_ts` is UTC; `created_at` is warehouse local time—always convert before joining.
- `[EXAMPLE — replace on Day 1]` **Internal QA accounts:** `status = 'active'` includes internal test rows unless filtered with `is_internal = false`.

## Leakage & Backfill Traps
- `[EXAMPLE — replace on Day 1]` **Nightly overwrite tables:** `dim_account_score` is overwritten nightly; training joins MUST use `snap_account_score` on `as_of_date`.

## Temporary Workarounds (`perishable` — Retire When Condition Clears)
- `[EXAMPLE — replace or delete]` Upstream partition lag on `fct_events` requires `event_date <= current_date - 2` until pipeline backfill ticket `DATA-1234` closes. <!--perishable: 2026-12-14 | expiry: DATA-1234 closed-->

## Failed Modeling / Pipeline Dead Ends
- `[EXAMPLE — replace or delete]` Unsmoothed target encoding on high-cardinality entity IDs degraded OOT PR-AUC on cold-start segments—do not retry without hierarchical shrinkage.
