# Data governance

Plain-English guide to how this retail reporting project keeps data **usable and trustworthy**.

Written for recruiters and business owners. Field definitions live in [data-understanding.md](./data-understanding.md). Cleaning and tests: [data-transformation.md](./data-transformation.md).

Learning reference: *Intelligent Data Governance For Dummies* (Hitachi Vantara, Lawrence C. Miller). Structural inspiration: [maketools-company/datagovernance-as-code](https://github.com/maketools-company/datagovernance-as-code) (Apache License 2.0). Demo data is synthetic.

---

## 1. What governance means here

Governance is the set of rules that keep reporting data fit for decisions. Four pillars show up in this repo:

| Pillar | In plain words | Retail example | What this repo does |
|--------|----------------|----------------|---------------------|
| **Availability** | People can get the numbers when they need them | Owner opens Power BI after a green refresh | Pipeline exports gold Parquet; ask-your-data reads live gold |
| **Usability** | Everyone uses the same meaning for a metric | “Revenue” means the same in chat and dashboards | One glossary; gold is the only reporting source |
| **Integrity** | Numbers add up and keys join cleanly | GST on a receipt matches ex-GST + tax | dbt tests (GST identity, returns sign, keys, SCD windows) |
| **Security** | Sensitive personal data stays out of reports and AI | Customer email never appears in gold or the AI prompt | Classification + CI checks; gold allowlist; blocked file reads |

*Pointers: `governance/`, `dbt_model/tests/`, `text2sql/executor.py`, Power BI export under `powerbi/`.*

---

## 2. Where data comes from

MySQL (POS and online orders) is the **system of record** — the shop’s official transaction books. The warehouse and reports **consume** that data; they do not invent sales.

Ask-your-data is a **consumer**: it answers questions from gold only. It cannot write back to MySQL or invent rows.

*Pointers: `ingestion/load_mysql.py`, `dbt_model/models/sources.yml` (`mysql_oltp`), `text2sql/`.*

---

## 3. Seven governance functions (mapped to this repo)

Classic governance lists seven jobs. Here is an honest map — only what the code actually does.

| Function | Retail example | In this repo |
|----------|----------------|--------------|
| **Data delivery & access** | Owner gets a stable daily sales view | Public mart `sales_daily_v1` with an enforced contract (stable columns/types — like a small data API). Ask-your-data may query only allowlisted gold tables |
| **Data integrity** | A return must reduce sales, not inflate them | dbt tests: GST identity, returns with negative qty, relationships, SCD2 no-overlap |
| **Data lineage** | “Where did this dashboard number come from?” | dbt docs plus exposures to Power BI and Streamlit |
| **Data loss prevention** | Stop names/emails leaking into reports | Restricted PII kept out of gold and out of the AI schema prompt |
| **Data security** | AI must not read `.env` or raw tables | Gold allowlist, blocked file reads, `CODEOWNERS` review on sensitive paths |
| **Data synchronisation** | New trading days land without full reload | Incremental dlt **merge** load (dims by key; facts by `created_at`) |
| **Master data** | Customer moves state; history still joins | Customer history via SCD2 snapshot; product/staff versions come from source |

*Pointers: `dbt_model/models/gold/sales_daily_v1.sql`, `dbt_model/models/exposures.yml`, `dbt_model/snapshots/snapshot_customer.sql`, `ingestion/load_mysql.py`, `CODEOWNERS`.*

---

## 4. Governance as code (software policy engine)

Rules live in the same repo as the models and fail CI when broken — **non-invasive** governance (policy beside the pipeline, not a separate product).

| Piece | Role |
|-------|------|
| `classification.yaml` | Metadata tagging — each gold column gets a sensitivity level |
| `glossary.yaml` | Business glossary — one agreed definition per metric |
| `RULES.md` + `check_governance.py` | Written rules; rules 1–5 are machine-checked in CI after `dbt build` |

*Pointers: `governance/`, `scripts/check_governance.py`, `.github/workflows/ci.yml`.*

---

## 5. Data quality dimensions

| Dimension | Meaning | Retail example | Evidence here |
|-----------|---------|----------------|---------------|
| **Completeness** | Required fields are present | Product cost must exist or margin looks 100% | Not-null tests on cost; unit-cost singular test |
| **Consistency** | Same idea matches across fields | Inc-GST ≈ ex-GST + GST | GST identity test (2¢ tolerance) |
| **Accuracy** | Signs and joins are correct | Return lines have negative qty | Returns test; relationship tests |
| **Conformity** | Values follow agreed formats | State is `VIC`, not “Victoria” in one place and `VIC` in another | `au_state_code` macro; accepted values (e.g. channel) |

**Upstream quality:** fix bad data at the source when you can. `dbt source freshness` warns/errors when landings look stale.

**Reference data:** Australian state codes (macro) and the date dimension (`dim_date`) give shared calendars and geography labels.

*Pointers: `dbt_model/tests/assert_*.sql`, `dbt_model/macros/au_state_code.sql`, `dbt_model/models/sources.yml`, `dim_date`.*

---

## 6. Single source of truth (avoid dashboard fatigue)

One definition per metric lives in the glossary. Gold is the only reporting layer for Power BI and ask-your-data. That cuts “which dashboard is right?” arguments.

**Freshness for stakeholders** (no warehouse `imported_at` column in gold):

1. Last successful refresh with tests passed and Parquet exported  
2. Latest trading date in gold  
3. Engineering source-freshness windows on raw landings  

A green CI run proves checks passed on the committed seed — not that every store filed a complete day.

*Pointers: `governance/glossary.yaml`, pipeline runners under `orchestration/`.*

---

## 7. Honest gaps and out of scope

**Partial coverage**

- Classification is **labelled by hand**, not auto-detected from content  
- PII is removed **statically** (columns kept out of gold / prompt); not dynamic redaction of every cell at query time  
- Confidentiality / integrity / availability are only **partly** covered; **auditability** is mainly git history + PR review (`CODEOWNERS`)

**Out of scope for this portfolio**

- Object-storage protections (replication, versioning, erasure coding)  
- Mobile governance / geo-fencing  
- eDiscovery / legal holds  
- Multi-structured data (chat, voice)

Other known limits: incremental facts use a `created_at` cursor (in-place edits with an old timestamp may be missed); tests do not prove every total is economically perfect; read-only AI does not guarantee a correct business answer.

---

## 8. Privacy framing

Keeping names, email, and phone out of gold and the AI prompt **limits personal data exposure** in reports and chat tools if systems are breached. It **does not stop hacking**. That matches the spirit of Australian Privacy Principle 11 (security of personal information) — reduce what is exposed — without claiming a full security program.

Secrets stay in local `.env` (never committed). Demo data is synthetic.

*Pointers: `governance/classification.yaml`, `text2sql/schema.py`, `text2sql/pii.py`, gold `dim_customer` / `dim_staff`.*

---

## 9. Credits and change log

| Credit | Role |
|--------|------|
| *Intelligent Data Governance For Dummies* (Hitachi Vantara, Lawrence C. Miller) | Learning reference for pillars, functions, and quality language |
| [maketools-company/datagovernance-as-code](https://github.com/maketools-company/datagovernance-as-code) (Apache License 2.0) | Structural inspiration for classification / glossary / rules as code |

| Date | Change |
|------|--------|
| 2026-12-12 | Plain-English rewrite for business readers (pillars, seven functions, quality, gaps) |
| 2026-12-12 | Governance lite: classification, glossary, RULES, CI checker, PII out of gold/AI, `sales_daily_v1` |
| 2026-11-19 | Freshness, contracts, exposures, business-rule tests, `au_state_code` |
| 2026-09-17 | First governance / glossary / refresh notes |
