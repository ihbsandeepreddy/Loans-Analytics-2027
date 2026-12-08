# Lekhāparīkṣā: Loans Analytics

A local-first analytics app for NBFC loan-book reviews (SRE 2410 limited reviews). It lands
client loan reports as Parquet, standardises them to the A25 column dictionary of the
audit-program workbook, runs the A20 procedures as a catalog of checks on DuckDB, and gives
the auditor dashboards and Excel working papers. The A21 advanced checks come next.

See [docs/INTERFACES.md](docs/INTERFACES.md) for the contracts between modules.

## Quick start

```bash
pip install -e ".[dev]"
pytest

lekha init ./engagements/ltf-q3                          # create an engagement folder
export LEKHA_PII_KEY=<per-engagement secret>             # for PII tokenisation
lekha ingest ./engagements/ltf-q3 "Loan Book Dec.xlsx" "POS Report Dec.csv" \
      --as-on-date 2026-12-31
lekha status ./engagements/ltf-q3
lekha check run ./engagements/ltf-q3 --sheet a20         # run the A20 checks
lekha export ./engagements/ltf-q3                        # Excel working papers
pip install -e ".[ui]" && lekha ui ./engagements/ltf-q3  # dashboards on localhost
```

Then query the typed data with DuckDB:

```python
from lekha.storage import Engagement, open_catalog
con = open_catalog(Engagement.create("./engagements/ltf-q3"))
con.sql("SELECT product_code, sum(outstanding_principal) FROM silver_ead GROUP BY 1")
```

## Layout

| Path | What |
|---|---|
| `src/lekha/types.py` | The 7 A25 business types, their DuckDB types, and parsing rules |
| `src/lekha/dictionary/` | A24 reports + A25 columns as typed models; `data/dictionary.yaml` is generated from the workbook |
| `src/lekha/storage/` | Engagement folder, Parquet writer, `manifest.json`, `catalog.duckdb` views |
| `src/lekha/schemas/` | Fixed contracts: lineage columns, Results (exceptions, check runs) |
| `src/lekha/intake/` | Read files, find header row, detect report, map headers, type to Silver |
| `src/lekha/checks/` | Check engine: runs `checks/a20` / `checks/a21` specs and writes Results |
| `src/lekha/review.py` | Auditor dispositions of exceptions (append-only log) |
| `src/lekha/reporting/` | Run read-back, Excel working papers, dashboard queries |
| `src/lekha/ui/` | Streamlit dashboards (`lekha ui`) |
| `checks/` | The 208 check specs and their implementations |
| `synthetic/` | Synthetic loan-book generator with planted exceptions (tests only) |
| `src/lekha/cli.py` | `lekha` command |

## Rebuilding the dictionary

The workbook (`V2_NBFCs_Enagagement_AuditProgram_MasterFile.xlsx`) is the source of truth
and is not committed. After it changes:

```bash
lekha dictionary build --workbook path/to/workbook.xlsx
LEKHA_WORKBOOK=path/to/workbook.xlsx pytest tests/test_dictionary.py   # confirms YAML is current
```

## Data rule

No client data is committed or used in CI, and no client data is ever sent to an LLM.
Tests use hand-written and synthetic fixtures only.
