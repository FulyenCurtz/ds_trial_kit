---
name: option-0
description: "Symptom + Goal First technical diagnosis with mandatory Option 0 (do nothing / simplify) before writing code."
disable-model-invocation: true
---

**Do NOT call any tools, run terminal commands, search the workspace, or edit files on this turn.** *(Operator: open a **brand-new chat**—or Turn 1 before coding—manually set to **Ask** mode, and state the observed symptom, target metric/goal, and 1–2 relevant file or model names.)*

Diagnose the observed symptom and target goal below from first principles before proposing changes.

### Rules
1. **Challenge premises if needed:** If the stated symptom points to an upstream data, schema, or evaluation-harness bug rather than model/code complexity, say so plainly.
2. **Always include Option 0 (Do Nothing / Delete / Simplify):** Make the strongest honest case for NOT adding new code, features, or SQL layers (e.g., fixing 1 root-cause line, deleting stale logic, or accepting current behavior).
3. **Provide a compact 3-option comparison:**
   - **Option 0 (Do Nothing / Simplify)**
   - **Option 1 (Smallest Surgical Fix)**
   - **Option 2 (Full / Generalized Approach — note maintenance & token cost)**
4. **Surface non-obvious DS/dbt risks:** Call out grain, backfill, OOT leakage, or compute/warehouse cost implications for each option.

### Required Output Format (`<= 20` lines)
- **Root-Cause Diagnosis (2–3 bullets):** Most likely cause + 1 quick verification check before editing.
- **3-Option Table:** `Option | What Changes | Risk / Tradeoff | Cost to Maintain`
- **Recommendation:** Pick one option (including Option 0 when justified) and state the exact acceptance test that proves it worked.
