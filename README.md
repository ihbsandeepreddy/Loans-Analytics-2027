# Lekhāparīkṣā: Loans Analytics

A local-first analytics app for NBFC loan-book reviews (SRE 2410 limited reviews). It lands
client loan reports as Parquet, standardises them to the A25 column dictionary of the
audit-program workbook, runs the analytics (in the order of the audit process) as a catalog
of checks on DuckDB, and gives the auditor dashboards, one Excel analytics workbook with CSV
exception lists, and a PDF summary. All 208 analytics run: the 142 core checks (A20) and 66
advanced analytics (A21) covering RBI IRACP/SMA, CRILC/CIC, ALM, Ind AS 109 ECL and EIR,
substantive analytical procedures (SA 520), fraud networks, process mining, vintage and roll
rates, recovery, loan transfers and Ind AS 107 / Schedule III disclosures.

See [docs/INTERFACES.md](docs/INTERFACES.md) for the contracts between modules.

## Install on Windows (no Python, Git or Node.js needed)

1. Right-click `Lekha-1.0.0-windows-x64.zip`, choose **Properties**, tick **Unblock**, then
   extract the whole zip.
2. Double-click **Install Lekha.cmd**, then start the app with one click on the **Lekha**
   icon (desktop or Start menu). It opens in its own window; closing the window stops it.

The zip is the app only (no engagements, no client data), so it can be passed to colleagues.
`READ ME FIRST.txt` in the zip covers updating, removing and problems.

**Why no `Lekha.exe`.** Windows Smart App Control and company allow-lists block programs and
libraries that are not code-signed. The icon therefore starts the official, signed
`pythonw.exe` (no console), and the window is Microsoft Edge in app mode (`--app`, a profile
of its own), which every Windows 10/11 PC has and trusts. On a PC with Smart App Control on,
Windows can still block the package's unsigned data libraries (pyarrow, DuckDB) until it has
looked them up; the installer retries, and the lasting fix is to sign every `.exe`, `.dll`
and `.pyd` in the package with a code-signing certificate (for example Azure Artifact
Signing) before zipping it.

**Building the package** (needs Python, Node.js and internet access):

```powershell
cd desktop
npm ci
npm run build
cd ..
python packaging/build_windows.py      # writes build\windows\Lekha-<version>-windows-x64.zip
python packaging/smoke_package.py build\windows\Lekha-1.0.0-windows-x64   # end-to-end check
```

CI builds and checks the same package on every pull request (`.github/workflows/desktop.yml`).
See `docs/USER_GUIDE.md` for auditors and `docs/SECURITY.md` for the security review.

## Install from source

You need **Python 3.11, 3.12 or 3.13** and **Git** (or download the ZIP from GitHub). Everything
runs locally: no client data leaves your machine.

**Windows (PowerShell)**

```powershell
winget install Python.Python.3.12 Git.Git          # skip what you already have; reopen PowerShell
git clone https://github.com/ihbsandeepreddy/Loans-Analytics-2027.git
cd Loans-Analytics-2027
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e ".[all]"
.venv\Scripts\python.exe -m pip install -r synthetic/requirements.txt   # for the demo book
```

**macOS / Linux**

```bash
git clone https://github.com/ihbsandeepreddy/Loans-Analytics-2027.git
cd Loans-Analytics-2027
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[all]" -r synthetic/requirements.txt
```

Keep the `-e` (editable install): the check catalog is read from the repository's `checks/`
folder.

## Open the app

- **Windows:** double-click `start-lekha.bat` in the repository folder, or run
  `.venv\Scripts\python.exe -m lekha ui` in PowerShell.
- **macOS / Linux:** run `./start-lekha.sh`, or `.venv/bin/python -m lekha ui`.

The app opens in your browser at http://localhost:8501. It runs only on your computer.

These launchers use `python.exe` directly, so they work where Windows Smart App Control
blocks the `lekha.exe` launcher. Every command below also runs as `python -m lekha ...`.

### Desktop app (new design)

The same workflow in the React desktop design: double-click `start-lekha-desktop.bat`
(macOS / Linux: `./start-lekha-desktop.sh`), or run
`.venv\Scripts\python.exe -m lekha desktop`. It opens the app in your browser on
http://127.0.0.1:8502 (`--window` opens it in its own app window instead, and stops the
engine when that window closes); always start it from the launcher, because the address it opens
carries a key for that run (a bookmark of the bare address shows "not connected"). Starting
it again while it runs reopens the running app. The first start builds the screens with
Node.js (install the LTS from https://nodejs.org once); after that Node is not needed. Both apps read and write the same engagement folders, so you can
switch between them. See `desktop/README.md` for the Electron window and development.

## Using the app

Everything is done from the browser, in the order of the left menu:

1. **Start** - create an engagement (one folder per client per quarter) or click
   **Create demo engagement** to try it on a synthetic book with planted exceptions. Engagements
   live in the workspace folder shown in the sidebar (default
   `C:\Users\<you>\Lekha\engagements`; change it in the sidebar). The page lists where each
   kind of file is kept.
2. **PII key** (sidebar) - type the engagement's secret. PAN, Aadhaar, names, phone numbers
   and account numbers are replaced by keyed tokens, so reports with PII need it. Use the same
   key for every load of an engagement; the app warns if the key differs from the one used
   before. The key is not saved.
3. **Load data** - upload client files (CSV, TXT, TSV, XLSX; save `.xls` as `.xlsx`) or pick
   a folder on this computer, enter the tape (as-on) date, and load. Load one tape date at a
   time. The report type and header row are detected; if not, pick the report and load again.
4. **Column mapping** - reports with headers to review come first. Choose the A25 column for
   each suggested or unmatched header (or ignore it) and save; the data is rebuilt for every
   loaded tape of that report.
5. **Data readiness** - what was received, rejected rows, missing required columns.
6. **Find records** - look up any LAN, customer or value across every loaded file.
7. **Analytics settings** - cut-off date, limits and tolerances for this client (87 found
   across the analytics), review periods (tape, month, quarter, half-year, year or custom),
   risk scoring, the customer risk profile size and the TOC/TOD sample size.
8. **Run checks** - run the analytics with the saved settings. A progress bar shows each
   check. A check whose data was not received shows *Not run, data not received*.
9. **Exception explorer** - filter exceptions, record dispositions (reviewer initials and a
   comment), and open a LAN's history. **Engagement home** and **Portfolio analytics** give the
   overview.
10. **Outputs** - export the analytics workbook (how to use, summary, lead sheet, exception
   register, LAN-wise view, customer risk profile, TOC/TOD sample, trends, control totals,
   data profile) with a folder of CSVs holding every exception, and the PDF summary. Files
   are kept in `<engagement>\exports\` and never overwritten.

Tools in the desktop app: **SQL workbench** (read-only queries on the loaded data) and
**System monitor** (memory and processor use; the engine's memory and thread limits).

## Built for large books

Every client file is converted once to compressed Parquet (Bronze: the text as received;
Silver: typed, standard columns, PII tokenised) and queried in place by DuckDB through views
in `catalog.duckdb`. Nothing loads a whole file into Python: CSVs stream through Arrow,
analytics and exports run as DuckDB queries, and DuckDB spills to `<engagement>\.tmp` when
data exceeds its memory limit (2 GB by default; change it on System monitor). Measured on a
16 GB laptop: 2 crore rows load in about a minute at 2.2 GB peak memory.

Keep the workspace folder out of shared or synced locations you do not control: it holds the
client files.

## Command line (optional)

The same steps as commands, for scripting (`python -m lekha` works everywhere):

```bash
python -m lekha init ./engagements/ltf-q3-fy27
export LEKHA_PII_KEY="<engagement secret>"        # PowerShell: $env:LEKHA_PII_KEY = "..."
python -m lekha ingest ./engagements/ltf-q3-fy27 "Loan Book Dec.xlsx" --as-on-date 2026-12-31
python -m lekha status ./engagements/ltf-q3-fy27
python -m lekha check run ./engagements/ltf-q3-fy27 --sheet a20
python -m lekha export ./engagements/ltf-q3-fy27    # Excel working papers
python -m lekha summary ./engagements/ltf-q3-fy27   # PDF summary
python -m lekha demo ./engagements/demo             # synthetic book end to end
```

## Update to the latest version

Close the app (Ctrl+C in its window), then in the repository folder:

```powershell
git pull
.venv\Scripts\python.exe -m pip install -e ".[all]"     # macOS / Linux: .venv/bin/python -m pip ...
```

## Troubleshooting

| Message | What to do |
|---|---|
| `lekha.exe` blocked by Smart App Control | Use `start-lekha.bat` or `python -m lekha ...` |
| `No module named lekha` | Use the venv's Python: `.venv\Scripts\python.exe -m lekha ui` |
| `... has PII columns; set LEKHA_PII_KEY` | Enter the PII key in the sidebar (or set `LEKHA_PII_KEY` for the command line) |
| `cannot tell which report ... is` | Pick the report on **Load data** (or `--report` on the command line) |
| `.xls is not supported` | Open in Excel and save as `.xlsx` |
| Port 8501 busy | `python -m lekha ui --port 8502` |
| Desktop app says "not connected to the running app" | Close the tab and start the app again from its shortcut or launcher |
| `could not listen on 127.0.0.1:8502` | Another program uses the port: `python -m lekha desktop --port 8503` |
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
| `src/lekha/reporting/` | Run read-back, analytics workbook and CSVs (`workbook.py`, `insights.py`), PDF summary, dashboard queries |
| `src/lekha/settings.py` | Per-engagement analytics settings: parameters, periods, outputs, scoring |
| `src/lekha/tools.py`, `limits.py` | Find records, SQL workbench, system monitor; engine memory and threads |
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
