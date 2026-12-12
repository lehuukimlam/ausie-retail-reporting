"""Check the governance rules in governance/RULES.md (rules 1-5). Run after `dbt build`.

Usage: python scripts/check_governance.py
Exit code 1 if any rule fails.
"""
import json
import sys
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "duckdb_warehouse" / "warehouse.duckdb"
MANIFEST = ROOT / "dbt_model" / "target" / "manifest.json"
LEVELS = {"public", "internal", "confidential", "restricted"}

errors = []


def fail(rule, msg):
    errors.append(f"[Rule {rule}] {msg}")


def gold_columns():
    """{table: {column, ...}} for every table in the gold schema."""
    con = duckdb.connect(str(DB), read_only=True)
    rows = con.execute(
        "select table_name, column_name from information_schema.columns "
        "where table_schema = 'main_gold'"
    ).fetchall()
    con.close()
    tables = {}
    for t, c in rows:
        tables.setdefault(t, set()).add(c)
    return tables


def classified_columns(cfg):
    """({table: {column: level}}, restricted names)."""
    result, restricted = {}, set()
    for table, levels in cfg["columns"].items():
        result[table] = {}
        for level, cols in levels.items():
            if level not in LEVELS:
                fail(1, f"{table}: unknown level '{level}'")
            for c in cols or []:
                if c in result[table]:
                    fail(1, f"{table}.{c} is classified twice")
                result[table][c] = level
                if level == "restricted":
                    restricted.add(c)
    return result, restricted


def main():
    cfg = yaml.safe_load((ROOT / "governance" / "classification.yaml").read_text())
    glossary = yaml.safe_load((ROOT / "governance" / "glossary.yaml").read_text())
    gold = gold_columns()
    labels, restricted = classified_columns(cfg)

    # Rule 1: every gold column classified, no stale labels
    for table, cols in gold.items():
        for c in sorted(cols - set(labels.get(table, {}))):
            fail(1, f"{table}.{c} has no sensitivity level")
    for table, cols in labels.items():
        for c in sorted(set(cols) - gold.get(table, set()) - restricted):
            if cols[c] != "restricted":
                fail(1, f"{table}.{c} is classified but not in gold (stale label)")

    # Rule 2: restricted columns must not be in gold
    for table, cols in gold.items():
        for c in sorted(cols):
            if labels.get(table, {}).get(c) == "restricted":
                fail(2, f"{table}.{c} is restricted (PII) but exists in gold")

    # Rule 3: restricted column names must not be in the AI schema prompt
    sys.path.insert(0, str(ROOT))
    from text2sql.schema import build_schema_prompt
    prompt = build_schema_prompt().lower()
    for c in sorted(restricted):
        if f"- {c} (" in prompt:
            fail(3, f"restricted column '{c}' is listed in the text2sql prompt")

    # Rule 4: gold models have description + owner
    manifest = json.loads(MANIFEST.read_text())
    for node in manifest["nodes"].values():
        is_gold_model = node.get("resource_type") == "model" and (
            node.get("schema") == "main_gold"
            or str(node.get("path", "")).startswith("gold/")
        )
        if not is_gold_model:
            continue
        if not node.get("description", "").strip():
            fail(4, f"{node['name']} has no description")
        owner = (
            node.get("config", {}).get("meta", {}).get("owner")
            or node.get("meta", {}).get("owner")
        )
        if not owner:
            fail(4, f"{node['name']} has no owner")

    # Rule 5: glossary metrics are complete and point at real columns
    for m in glossary["metrics"]:
        for field in ("definition", "grain", "owner"):
            if not m.get(field):
                fail(5, f"metric {m['name']} has no {field}")
        for ref in m.get("columns", []):
            t, c = ref.split(".")
            if c not in gold.get(t, set()):
                fail(5, f"metric {m['name']} uses {ref}, which is not in gold")

    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} governance problem(s).")
        return 1
    print("Governance checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
