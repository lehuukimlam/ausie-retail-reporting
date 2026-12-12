# Governance rules

Inspired by [maketools-company/datagovernance-as-code](https://github.com/maketools-company/datagovernance-as-code) (Apache-2.0), simplified for this one project.
Goal: reduce the chance that **personal data (PII)** ends up in reports or in the AI prompt. This does not stop hacking in general.

| # | Rule | Checked by |
|---|------|-----------|
| 1 | Every gold column has exactly one sensitivity level in `classification.yaml`. | `scripts/check_governance.py` |
| 2 | Columns marked `restricted` (PII) do not exist in gold tables. | `check_governance.py` (reads the DuckDB warehouse) |
| 3 | No `restricted` column name appears in the text-to-SQL schema prompt. | `check_governance.py` |
| 4 | Every gold model has a description and an `owner` in `meta`. | `check_governance.py` (reads dbt manifest) |
| 5 | Every glossary metric lists columns that exist in gold, and has a definition, grain and owner. | `check_governance.py` |
| 6 | Gold keys are unique and fact keys point to a real dimension row. | dbt tests (`unique`, `not_null`, `relationships`) |
| 7 | Changes to governance files, gold models or the AI prompt need review by the owner. | `CODEOWNERS` + branch protection on `main` |
