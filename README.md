# Lekhāparīkṣā: Loans Analytics

A local-first analytics app for NBFC loan-book reviews (SRE 2410 limited reviews). It lands
client loan reports as Parquet, standardises them to the A25 column dictionary of the
audit-program workbook, runs the A20 procedures as a catalog of checks on DuckDB, and gives
the auditor dashboards, Excel working papers and a PDF summary with the A27 closure
checklist. The A21 advanced checks come next.

See [docs/INTERFACES.md](docs/INTERFACES.md) for the contracts between modules.

## Install on your computer

You need **Python 3.11, 3.12 or 3.13** and **Git** (or download the ZIP from GitHub). Everything
runs locally: no client data leaves your machine.

**Windows (PowerShell)**

```powershell
winget install Python.Python.3.12 Git.Git          # skip what you already have; reopen PowerShell
git clone https://github.com/ihbsandeepreddy/Loans-Analytics-2027.git
cd Loans-Analytics-2027
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1                         # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -e ".[all]"                            # app + dashboards + PDF
pip install -r synthetic/requirements.txt          # only for the demo below
lekha --help
```

**macOS / Linux**

```bash
git clone https://github.com/ihbsandeepreddy/Loans-Analytics-2027.git
cd Loans-Analytics-2027
python3.12 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[all]"
pip install -r synthetic/requirements.txt
lekha --help
```

Keep the `-e` (editable install): the check catalog is read from the repository's `checks/`
folder. Activate the virtual environment (`.venv\Scripts\Activate.ps1` or
`source .venv/bin/activate`) in every new terminal before using `lekha`.

## Try it first on a synthetic book

```bash
lekha demo ./engagements/demo            # about a minute for 1,000 loans
lekha ui ./engagements/demo              # dashboards open at http://localhost:8501
```

`demo` generates a synthetic loan book with planted exceptions (no client data), loads it,
runs all 142 A20 checks, and writes the Excel working papers and the PDF summary under
`engagements/demo/exports/`. The planted answers are in
`engagements/demo-synthetic-book/truth/anomalies.csv`.

## Run on client files

1. **Create the engagement folder** (one per client per quarter):

   ```bash
   lekha init ./engagements/ltf-q3-fy27
   ```

2. **Set the PII key** for this engagement. PAN, Aadhaar, names, phone numbers and account
   numbers are replaced by keyed tokens in the Silver layer, so every report with PII needs
   it. Use one secret per engagement, keep it in your password manager, and use the same
   one for every load of that engagement.

   ```powershell
   $env:LEKHA_PII_KEY = "<engagement secret>"      # Windows PowerShell
   ```
   ```bash
   export LEKHA_PII_KEY="<engagement secret>"      # macOS / Linux
   ```

3. **Load the client reports** (CSV, TXT, TSV or XLSX; `.xls` must be saved as `.xlsx`
   first). Load each tape date separately; the report type and the header row are detected
   and client headers are mapped to the A25 standard names:

   ```bash
   lekha ingest ./engagements/ltf-q3-fy27 "Loan Book Dec.xlsx" "POS Report Dec.csv" --as-on-date 2026-12-31
   lekha ingest ./engagements/ltf-q3-fy27 "POS Report Nov.csv" --as-on-date 2026-11-30
   lekha status ./engagements/ltf-q3-fy27     # what was loaded, rejected rows, reports still missing
   ```

   If a report is not detected, name it: `--report "Loan Master"` (names are listed by
   `lekha dictionary show`). For a workbook with several sheets add `--sheet <name>`, and
   for an unusual header position `--header-row <n>`.

4. **Run the checks**:

   ```bash
   lekha check run ./engagements/ltf-q3-fy27 --sheet a20
   lekha check run ./engagements/ltf-q3-fy27 --refs II-01,NP-02   # just some checks
   ```

   A check whose data was not received is reported as *Not run, data not received*, not
   as a failure.

5. **Review and export**:

   ```bash
   lekha ui ./engagements/ltf-q3-fy27         # dashboards; review exceptions and record decisions
   lekha export ./engagements/ltf-q3-fy27     # Excel working papers (with the A27 closure sheet)
   lekha summary ./engagements/ltf-q3-fy27    # PDF summary with the A27 closure checklist
   ```

   Exports are written to `engagements/<name>/exports/run_id=<run>/` and never overwritten.
   The dashboards have the same export buttons.

Keep the `engagements/` folder outside any shared or synced location you do not control: it
holds the client files.

## Update to the latest version

```bash
git pull
pip install -e ".[all]"
```

## Troubleshooting

| Message | What to do |
|---|---|
| `lekha: command not found` / not recognised | Activate the virtual environment first |
| `... has PII columns; set LEKHA_PII_KEY` | Set `LEKHA_PII_KEY` in this terminal (step 2) |
| `cannot tell which report ... is` | Add `--report "<A24 report name>"` |
| `.xls is not supported` | Open in Excel and save as `.xlsx` |
| Dashboard port busy | `lekha ui <engagement> --port 8502` |
| `the PDF summary needs ReportLab` | `pip install -e ".[pdf]"` |

## For developers

```bash
pip install -e ".[dev,all]" && pip install -r synthetic/requirements.txt
ruff check src tests && ruff format --check src tests && pytest
```

Query the typed data with DuckDB:

```python
from lekha.storage import Engagement, open_catalog
con = open_catalog(Engagement.create("./engagements/ltf-q3-fy27"))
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
| `src/lekha/reporting/` | Run read-back, Excel working papers, PDF summary, A27 closure checklist, dashboard queries |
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

Columns the checks need but A25 does not define yet (months on book, covered / uncovered
exposure, gross book value) are kept in `src/lekha/dictionary/data/extensions.yaml`. The
build fails once A25 defines one of them; then remove it from that file.

## Data rule

No client data is committed or used in CI, and no client data is ever sent to an LLM.
Tests use hand-written and synthetic fixtures only.
