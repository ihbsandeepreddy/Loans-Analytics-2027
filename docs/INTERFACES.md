# Module interfaces

This file is the contract between the foundation (dictionary, storage, intake) and the
modules built on top of it: the synthetic data generator, the check catalog and runner,
Gold models, review, reporting and UI. Modules talk only through these tables and Python
entry points.

## 1. Dictionary (A24 + A25)

Source: sheets A24 and A25 of the audit-program workbook, compiled into
`src/lekha/dictionary/data/dictionary.yaml` (generated, committed), plus the columns A25
lacks from `dictionary/data/extensions.yaml` (open question 3).

| Fact | Value |
|---|---|
| Reports (A24) | 42 |
| Column rows (A25) | 397 |
| Unique standard column names | 240 |
| Business types | 7: Amount 106, Text 105, Date 70, Code 58, Rate 27, Integer 22, Flag 9 |
| Required | Key 68, Y 129, N 200 |

```python
from lekha.dictionary import load_dictionary

d = load_dictionary()
d.reports                       # tuple[ReportSpec], in A24 order
d.report("EAD")                 # by standard name, slug ("ead") or slugifiable name ("GL/TB")
r = d.report("loan_master")
r.slug, r.name, r.name_variants # "loan_master", "Loan Master", ("Loan Book", ...)
r.key_columns                   # ("lan",)
r.required_columns              # Key + Y columns
r.columns                       # tuple[ColumnSpec] in A25 order
r.arrow_schema()                # pyarrow schema of the Silver table (without lineage)
r.pydantic_model()              # Pydantic row model; Key columns required
c = r.column("roi_pct")
c.data_type, c.physical_type    # DataType.RATE, "DECIMAL(9,4)"
c.aliases, c.required, c.scope, c.procedure_refs, c.pii
d.alias_index                   # normalised alias -> standard name, all reports
```

**Report slugs** are the table names everywhere (`silver_<slug>`, folder names). Slug rule:
lower case, non-alphanumerics to `_` (`GL/TB` -> `gl_tb`,
`Product Master / Rate Grid` -> `product_master_rate_grid`). Run `lekha dictionary show`
for the full list.

**Rules the builder enforces** (A25 notes 4 and 5): every alias maps to one standard column
across all reports, and a standard name has one type everywhere. The dictionary build fails
otherwise. Aliases are matched after normalisation: lower case, `%` -> `pct`, every other
non-alphanumeric run -> one space (`"Loan A/c No."` -> `"loan a c no"`).

**Procedure refs** are copied from A25 as written. A25 cites `DC-xx` where A20 uses
`DCI-xx`; the check catalog should treat the A20 refs as canonical and map `DC-` to `DCI-`.

## 2. Data types

| A25 type | Silver type | Accepted raw forms |
|---|---|---|
| Amount | `DECIMAL(18,2)` | `1,00,000.50`, `(500)` = -500, `-500`, `₹ 5,000`, `Rs. 75`, `INR 10`, `1,500 Cr` = -1500, `1500Dr` = 1500, `1.5E+07` |
| Rate | `DECIMAL(9,4)` | `12.5`, `12.5%`. Stored as percent. A warning is logged if most values are under 1 |
| Integer | `INTEGER` (`BIGINT` for `*_count`) | `12`, `1,200`, `12.0`. `12.5` is rejected |
| Date | `DATE` (`TIMESTAMP` for `*_timestamp`) | One format detected per column (day-first wins ties; only years 1900-2100 count, so `01-Jul-26` is `%d-%b-%y`); same field order with other separators; a time of day on a `DATE` column is dropped (`01-Jul-2026 10:34:08`); ISO; Excel serials. Years outside 1900-2100 rejected |
| Flag | `BOOLEAN` | Y/N, Yes/No, 1/0, True/False, T/F |
| Code | `VARCHAR` | Upper-cased, trimmed, inner spaces collapsed |
| Text | `VARCHAR` | Trimmed, Unicode NFC |

Blank, `-`, `--`, `NA`, `N/A`, `N.A.`, `NULL`, `NONE`, `NIL`, `#N/A` mean missing for every
type. A `Cr` suffix or brackets mark a credit and give a negative amount (`-500 Cr`,
`(500) Cr` and `(500)` are all -500); a `Dr` suffix is a debit and keeps the sign.

**PII columns** (`pan`, `mobile_no`, `customer_name`, `address`, `email`, `birth_date`,
`bank_account_no`, `father_name`, `device_id`) are `VARCHAR` tokens in Silver:
`"T" + hex(HMAC-SHA256(engagement_key, normalised_value))[:20]`. Normalisation: mobile =
last 10 digits; email = lower case; birth date = ISO date; others = upper case, single
spaces. The same value gives the same token in every report, so joins on `pan` or
`bank_account_no` work. Use `lekha.intake.make_token(key, value)` in tests to compute
expected tokens. The key comes from `LEKHA_PII_KEY`.

## 3. Engagement folder and layers

```
<engagement>/
  landing/<report>/as_on_date=YYYY-MM-DD/<sha12>_<original name>   read-only copy
  bronze/<report>/as_on_date=YYYY-MM-DD/part-<load_id>.parquet     all VARCHAR, client headers
  silver/<report>/as_on_date=YYYY-MM-DD/part-<load_id>[.vN].parquet standard names, typed
  silver/_rejects/<report>/as_on_date=YYYY-MM-DD/part-<load_id>[.vN].parquet
  gold/<table>/as_on_date=YYYY-MM-DD/part-<n>.parquet              (Gold module, not built yet)
  results/run_id=<uuid>/exceptions.parquet, check_runs.parquet, run.json   (check engine)
  review/dispositions/part-<stamp>-<id>.parquet                    auditor decisions, append-only
  exports/run_id=<uuid>/working_papers_<stamp>-<id>.xlsx           Excel working papers
  exports/run_id=<uuid>/summary_<stamp>-<id>.pdf                   PDF summary (A27 included)
  mappings/<report>.yaml                                           header mapping, auditor-edited
  manifest.json                                                    every load
  catalog.duckdb                                                   views; safe to delete
```

`as_on_date=` in the path is the **tape date** the file was loaded for, also stored in each
row as `_tape_date`. It is a folder label, not a Hive partition column, so it never clashes
with a report's own `as_on_date` column.

Parquet: zstd level 3, row groups of 1,000,000 rows, written once
(`lekha.storage.write_query` refuses to overwrite).

### Lineage columns (every Bronze and Silver row)

| Column | Type | Meaning |
|---|---|---|
| `_load_id` | VARCHAR | manifest load |
| `_source_file` | VARCHAR | original file name |
| `_source_hash` | VARCHAR | SHA-256 of the original file |
| `_sheet` | VARCHAR | worksheet, XLSX only |
| `_row_no` | BIGINT | physical row/line number in the source file |
| `_tape_date` | DATE | tape date of the load |
| `_loaded_at` | TIMESTAMP | UTC load time |

### Silver

One table per A24 report. Columns are exactly the report's A25 columns in A25 order, with
the physical types above, followed by the lineage columns. Columns the client file lacked
are present and NULL. Rows reconcile: `rows_bronze = rows_silver + rows_rejected`.

A row is rejected (raw values kept in `rejects_<report>` with a `_reasons VARCHAR[]`) when a
present value does not parse, a Key column is blank, or a Key holds a footer such as
`Grand Total`. **Duplicate keys are not rejected**; they stay in Silver for DCI-03 and are
counted in the manifest.

### Catalog views (`lekha.storage.open_catalog(engagement)`)

| View | Contents |
|---|---|
| `silver_<slug>` | All current loads, typed. Exists for all 42 reports; empty when not received |
| `bronze_<slug>` | Current loads as received (only when received) |
| `rejects_<slug>` | Rejected rows (only when any) |
| `loads` | The manifest: `load_id, report, as_on_date, source_name, sha256, status, rows_bronze, rows_silver, rows_rejected, duplicate_keys, missing_required, control_totals, loaded_at, is_current` |
| `exceptions`, `check_runs` | Union of all Results files (only when any) |

Check readiness should use `loads` (is the report received for the tape? are its required
columns present?) rather than counting rows in an empty view.

Layer folders are named `as_on_date=<tape>`. Every `read_parquet` over a layer passes
`hive_partitioning=false`; otherwise DuckDB reads the folder name as a column and overwrites
a report's own `as_on_date` (or a raw Bronze header of that name).

## 4. Intake

```python
from lekha.intake import ingest_file, restandardise
rec = ingest_file(engagement, "POS Report Dec.xlsx", date(2026, 12, 31),
                  report=None,        # detected from file name, then headers
                  sheet=None, header_row=None, pii_key=key, force=False)
rec.status            # "silver" | "needs_mapping"
rec.mapping           # per header: source, standard, method, score
rec = restandardise(engagement, rec.load_id, pii_key=key)  # after editing mappings/<report>.yaml
```

- Formats: CSV/TXT/TSV (delimiter sniffed, UTF-8 or Latin-1), XLSX/XLSM. Fixed-width and
  `.xls` are not supported yet.
- Header row: the row among the first 30 with the most known aliases (title rows above it
  are skipped).
- Report detection: file name against A24 names and variants (longest match), else Jaccard
  overlap of headers with each report's columns.
- Header mapping: `confirmed` (mapping file) > `exact` (this report's names/aliases) >
  `other_report` (recorded, not loaded) > `fuzzy` (suggestion, not loaded until confirmed)
  > `unmapped`. Two headers on one column -> `conflict`, neither loaded.
- If a Key column is not mapped, the load stops at Bronze with status `needs_mapping`.
- Same bytes, same report, same tape: returns the existing load. A different file for the
  same report and tape supersedes the earlier one.

## 5. Results contract (check engine)

`lekha.schemas.EXCEPTIONS_SCHEMA` (one row per exception):
`run_id, check_ref, entity_type, entity_id, severity, amount_at_risk DECIMAL(18,2),
expected, actual, difference DECIMAL(18,2), details (JSON text), as_on_date,
source_report, source_load_id, source_row_no, status, reviewer, comment`.

`lekha.schemas.CHECK_RUNS_SCHEMA` (one row per check per run):
`run_id, check_ref, status, population_count, exception_count, amount_at_risk, parameters
(JSON text), started_at, runtime_seconds, code_version, message`.

`Severity`: High, Medium, Low. `CheckStatus`: Not started; Not run, data not received;
Run, no exceptions; Run, exceptions to review; Reviewed; Run failed.

Write them to `engagement.results_dir(run_id)/exceptions.parquet` and `check_runs.parquet`.
`lekha.schemas.ddl(name, schema)` gives the DuckDB `CREATE TABLE`.

`run.json` beside them is the run manifest: `run_id, engagement, created_at, period_start,
period_end, as_on_date, prev_tape` (the tape period-on-period analytics compared with),
`sheets, refs, code_version` and `loads` (every current Silver load
the run read: `load_id, report, as_on_date, source_name, sha256, rows_silver,
rows_rejected`). Working papers print it so every number traces to a client file.

**Dispositions** (`lekha.review`). Results files never change, so the status, reviewer and
comment columns of `exceptions.parquet` stay NULL; decisions go to
`review/dispositions/*.parquet` (`lekha.schemas.DISPOSITIONS_SCHEMA`: `check_ref, entity_id,
status, reviewer, comment, run_id, decided_at`). `Disposition`: Open; Explained, no
misstatement; Misstatement; Control deficiency; Follow up with client. The latest row per
`(check_ref, entity_id)` wins and applies to every run that flags that entity.
`review.record(e, [(ref, entity_id), ...], status, reviewer, comment, run_id)` and
`review.latest(e)`.

**Reading a run back** (`lekha.reporting`): `list_runs(e)`, `load_run(e, run_id=None)`
(newest by default; exceptions with dispositions applied, no decision = Open) and
`check_table(run)` (one row per check with spec fields, counts by severity, open items;
status becomes *Reviewed* when no exception of the check is Open).
`write_working_papers(e, run_id=None, out=None, max_rows=None)` writes the **analytics
workbook** `exports/run_id=<run>/Analytics_Workbook_<stamp>.xlsx` and, beside it, the folder
`Analytics_Workbook_<stamp>_csv/` (`exception_register.csv`, `lan_wise_exceptions.csv` and
one CSV per client report with exceptions; every row, since a sheet stops at about 10 lakh).
Sheets, in the auditor's house style (Aptos Narrow, navy headers, working-paper header block,
text columns 45 wide and others 15, wrap on headers only): How to use, Summary, Charts - MIS and risk
(up to 19 native Excel charts from `dashboard.dashboard`, `portfolio.aum_trend` and
`portfolio.dpd_mix`, each beside its data in columns A-F; a chart whose data is empty is
left out), Analytics
lead sheet (catalog in process order: `source_row` of the spec), Exception register
(finding in words, record key by its standard column name, the loan's terms from
`insights.PROFILE_COLUMNS`, disposition), LAN-wise exceptions, Customer risk profile
(top `outputs.risk_customers` by the `scoring` points), TOC-TOD sample (`outputs.sample_size`
LANs: one per analytic with LAN exceptions, then per product, then by risk score, then clean
loans), Trend analysis (one column per review period, Excel formulas for ratios, variance,
POS roll-forward and the income test), Control totals and Data profile. A report gets its own
`Exc - <report>` sheet only from `workbook.OWN_SHEET_FROM` exceptions. `max_rows` (default
`outputs.excel_rows_per_sheet`) caps each sheet; the CSV keeps the rest. Exports are never
overwritten. The analysis behind the sheets is in `lekha.reporting.insights`.
`closure_checklist(run, working_papers)` (A27) is still available to code but no longer
exported. `write_summary_pdf(e, run_id=None, out=None)` (extra `pdf`, ReportLab) writes the
PDF: run facts, headline figures, results by group, top checks by amount at risk, checks not
run, portfolio by product and the files read.
`lekha demo <engagement>` generates a synthetic book next to the engagement, loads it, runs
A20 and writes both exports.

## 5a. Check engine (`lekha.checks`)

```python
from lekha.checks import run_checks
s = run_checks(engagement, refs=None, sheets=("a20", "a21"),
               period_start=None, period_end=None,          # default: first / last EAD tape
               params={"AC-05": {"tolerance_abs": 5}},     # per-check overrides
               period_tapes=None)  # closing tapes of review periods: v_tapes / prev_tape follow them
s.results["AC-05"].status, s.flagged("AC-05"), s.results_dir
```

CLI: `lekha check list [--sheet a20]`, `lekha check run <engagement> [--refs A,B]
[--sheet a20] [--period-start D] [--period-end D]`.

- **Catalog.** Specs are `checks/<sheet>/*.yaml` (override the folder with
  `LEKHA_CHECKS_DIR`). The implementation is the spec's `impl.file`, next to it: a `.sql`
  file, or a `.py` module with `run(ctx)` returning a SQL string, an Arrow table or a
  DataFrame. Python modules may set `REQUIRES`, `POPULATION`, `PARAMS` and `SEVERITY`.
- **SQL header directives:** `-- requires: loan_master, ead` (report slugs; else the spec's
  A24 reports), `-- population: <SQL returning one count>`, `-- param name = <yaml value>`
  (implementation default), `-- severity high = <SQL condition>`.
- **Parameters:** implementation defaults, then non-null spec defaults, then run
  overrides. `{{name}}` in SQL becomes a literal of a parameter or of `period_start`,
  `period_end`, `as_on_date` (latest tape in the period) or `prev_tape`. An unknown name is
  an error.
- **Helper views and macros** (installed per run): `v_loan` and `v_customer` (one row per
  key), `v_ead` / `v_npa` / `v_int` with `tape`, `v_tapes(tape, prev_tape)`,
  `pmt(roi_pct, n, principal)`, `days(a, b)`, `mdiff(a, b)`.
- **Output columns:** `entity_id` (required), `entity_type`, `severity`, `amount_at_risk`,
  `expected`, `actual`, `difference`, `as_on_date`, `source_report`, `source_load_id`,
  `source_row_no`. Any other column goes into `details` (JSON), including `reason`.
  Severity comes from the output column, else the severity rules, else Medium.
- **Statuses:** no implementation file = Not started; a required report not received, or
  `lekha.checks.raw.DataNotAvailable` raised = Not run, data not received; an error = Run
  failed (the message is stored and the run continues).
- **Order:** `builds_on` (topological); `ALL` runs after everything else. A Python check
  sees the results already produced in the same run as `ctx.results` (ref to
  `CheckResult`); DS-05 (risk-based sampling) scores loans from them.
- **PII:** Silver holds tokens. A check that must test the raw value (PAN format, age from
  birth date, name matches) builds a query with `lekha.checks.raw.bronze_sql(ctx, report,
  columns, keys)`. The raw value is used inside that query only; outputs carry keys and
  derived values, never the PII.
- **Results** are written once per run to `results/run_id=<uuid>/` (section 5).
- **Interest checks** (II-01, RR-07) use the schedule method: the instalment's interest
  times days elapsed over days in the instalment period, not principal x ROI x days.
- **Golden scoring:** `lekha.checks.golden.ingest_synthetic(synth_dir, engagement, key)`
  loads a generator book; `score_run(results_dir, truth_dir)` gives found, missed and
  unexplained exceptions per check against `truth/anomalies.csv` and `truth/touched.csv`.
  `tests/test_checks_golden.py` runs it on a fresh seed.

## 5a-bis. Engagement settings (`lekha.settings`)

`<engagement>/settings.yaml` (a configuration file, rewritten on save): `review`
(`period_start`, `period_end` = cut-off), `params` (values by parameter name; one name
applies to every analytic that has it), `outputs` (`risk_customers`, `sample_size`,
`show_customer_names`, `excel_rows_per_sheet`), `scoring` (risk points) and `periods`
(`mode`: tape, month, quarter, half_year, year (Indian FY) or custom with
`custom: [{name, start, end}]`), `materiality` (`benchmark`: gross_loans, total_assets,
pbt, revenue or custom; `benchmark_amount`, blank with gross_loans = EAD principal on the
last tape up to the cut-off; `overall_pct` 0.01-10, `performance_pct` 10-100 and
`trivial_pct` 0-50, the last two of overall; `rationale`) and `team` (`firm`, `frn`,
`partner`, `preparer`, `reviewer`) and `iracp` (RBI provisioning rates in %:
`standard_pct`, `substandard_pct`, `d1_secured_pct`, `d2_secured_pct`, `d3_secured_pct`,
`doubtful_unsecured_pct`, `loss_pct`). `load_settings(e)` merges over `DEFAULTS`;
`save_settings(e, doc)` validates. `parameter_catalog(catalog)` lists every parameter with
label, unit, default, source, the analytics using it and its screen section;
`check_params(e, catalog)` gives `run_checks(params=...)`; `periods(e, tapes)` gives
`[{name, start, end, tapes, closing_tape}]`. The desktop's Run checks passes the saved
period, the parameters and (unless `mode` is tape) the periods' closing tapes.

**Review, sign-off and audit trail** (`lekha.signoff`): one append-only JSONL file,
`<engagement>/review/audit_trail.jsonl`; each line is `{id, at (UTC), event, os_user, ...}`.
Events: `signed` / `unsigned` (`role` preparer|reviewer, `name`, `refs`, `run_id`),
`note_raised` (`ref` or null, `text`, `name`, `run_id`), `note_responded` / `note_cleared`
(`note_id`, `response`, `name`), and app actions logged by the API: `run_completed`,
`exported`, `settings_saved`, `config_imported`, `dispositions`. `state(e, run_id)` gives
`{ref: {preparer, reviewer, open_notes}}` with each sign-off `{name, at, run_id, stale}`
(stale = given on another run). `sign(...)` returns `{signed, refused: {ref: why}}`: a
reviewer needs a current preparer sign-off by a different person and no open notes.
Withdrawing the preparation also withdraws the review. A torn last line is skipped.

**Materiality and draft observations** (`lekha.reporting.observations`):
`materiality(e, settings, as_on)` gives `{benchmark, benchmark_label, benchmark_amount,
benchmark_source, overall_pct, performance_pct, trivial_pct, overall, performance, trivial,
rationale}`. `draft(run, mat)` gives one observation per analytic still worth reporting:
`{no, ref, area, title, priority High|Medium|Low, criteria, condition, examples, cause,
effect, recommendation, management_response, exceptions, high, amount_at_risk,
above_performance_materiality, confirmed}`. Exceptions marked *Explained, no misstatement*
drop out; Low-only listings and amounts under clearly trivial are left out unless marked a
misstatement or control deficiency. High = confirmed, or high-severity exceptions whose
exposure reaches performance materiality, or high-severity FN/IP/BR/RG findings (material
by nature). `CRITERIA` holds the criteria and recommendation for every group code.

**RBI and Ind AS schedules** (`lekha.reporting.schedules`, on a catalog connection):
`tapes_for(con, period_start, as_on)` gives (opening, closing) tapes. `classify(con, tape,
rates)` builds temp table `_cls` (RBI class recomputed from DPD at borrower level, Ind AS
stage, `pos`, `ecl`, `secured` = covered amount capped at the outstanding, `iracp`).
`iracp_vs_ecl` gives the RBI 13-Mar-2020 comparison rows `{rbi_class, stage, loans, gross,
ecl, net, iracp, difference}`, `total`, `impairment_reserve` (aggregate IRACP above ECL),
GNPA / NNPA / PCR and flag mismatches. `npa_movement(con, opening, closing)` gives opening,
additions, upgrades, recoveries, write_offs, sold, closed, closing (`check` = 0) and the
ratios. `stage_movement` gives the Ind AS 107 lines by stage for `gross` and `ecl` and a
`transition` matrix. `disclosures(con, tape)` gives loans by security, top-20 borrowers,
top-4 NPAs, exposure by product and restructured loans.

**Configuration files** (`lekha.config_io`): `export_config(e)` gives `{format:
"lekha-config", format_version: 1, app_version, exported_at, exported_from, settings,
mappings: {report_slug: {client header: standard column or null}}}`: the settings and the
confirmed mappings only, never rows, file names, load history or the PII key.
`import_config(e, doc, settings=True, mappings=True, review_dates=False, pii_key=None)`
validates it, keeps the engagement's own review dates unless asked, skips mappings to columns
the dictionary does not have, and rebuilds Silver for reports already loaded.

**App window** (`python -m lekha desktop --window`, used by the package's shortcut with
`pythonw.exe`): `lekha.window` opens the page in Edge (else Chrome) with `--app` and a
profile under `%LOCALAPPDATA%\Lekha\window`; `serve(..., idle_exit=180, stop=event)` stops
the engine when that window process ends or no page has called the API for 3 minutes while
no task runs.

**Engine limits** (`lekha.limits`): `MEMORY_LIMIT` (`LEKHA_MEMORY_LIMIT`, default 2GB) and
`THREADS` apply to every DuckDB connection (loads, checks, catalog, queries). The System
screen changes them (`lekha.tools.set_engine_limits`) and saves them to
`<LEKHA_HOME or ~/.lekha>/engine.json`, read at start.

**Tools** (`lekha.tools`, read-only catalog connections): `sources(e)`,
`find_records(e, table|"*", column, op, value)` (ops: equals, contains, starts with,
ends with, greater than, less than, is blank; `*` searches every typed report with the
column), `sql_schema(e)`, `run_sql(e, query)` (one SELECT / WITH / DESCRIBE / SUMMARIZE;
writes and settings refused; first 1,000 rows and the count), `export_sql(e, query)`
(`exports/sql/query_<stamp>.csv`), `system_status(workspace)`, `clear_spill(workspace)`.

**Dashboard data** (`lekha.reporting.dashboard.dashboard(con, run)`): KPIs, stage mix,
monthly disbursements / collections / schedule demand (collection efficiency), yield and
weighted ROI, ticket / ROI / tenure distributions, vintage delinquency, branch and dealer
concentration, DPD roll rates, and the run's exceptions by group, branch, product and
analytic. A chart whose report is not loaded is empty.

## 5b. Dashboards (`python -m lekha ui [<engagement>] [--workspace <dir>]`)

Streamlit, bound to localhost, optional extra `.[ui]`. The whole workflow runs in the
browser; `start-lekha.bat` / `start-lekha.sh` launch it with `python -m lekha ui` (no
`lekha.exe`). The sidebar picks the workspace (default `LEKHA_HOME` or
`~/Lekha/engagements`), the engagement and the session-only PII key. Pages:

* Setup: **Start** (create an engagement, synthetic demo, folder locations), **Load data**
  (upload or folder, tape date, optional report / sheet / header row), **Column mapping**
  (confirm headers; rebuilds Silver for every current load of the report), **Data readiness**.
* Analytics: **Run checks** (progress bar), **Engagement home**, **Exception explorer**
  (filters, dispositions, open a LAN), **Portfolio analytics**.
* **Outputs**: export Excel / PDF and download every export.

The pages call `lekha.workflow`: `default_workspace`, `list_engagements`,
`create_engagement`, `key_bytes`, `key_status` / `check_pii_key` (the first key used is
remembered as an HMAC check value in `<engagement>/pii_key_check.txt`, never the key),
`ingest_uploads` / `folder_files(folder, recursive)` / `ingest_paths(..., base=)`
(per-file `LoadOutcome`, detection errors with candidates; the catalog is refreshed once per
batch, so `ingest_file(..., refresh=False)` / `restandardise(..., refresh=False)` callers
must call `refresh_catalog` themselves), `confirm_mappings`, `list_exports` and `run_demo`. `run_checks(...,
progress=fn)` calls `fn(done, total, ref)` before each check. Portfolio queries live in
`lekha.reporting.portfolio` and read Silver only, so PII stays tokenised. Charts
(`lekha.ui.charts`) use one fixed product-to-colour map and each has a table view.

## 5c. Desktop app (`python -m lekha desktop [--workspace <dir>] [--port 8502]`)

React screens in `desktop/` (built to `desktop/dist` with npm) served by `lekha.api`, a
standard-library HTTP server on `127.0.0.1` that also exposes a JSON API over the same
functions the Streamlit pages call (`lekha.workflow`, `run_checks`, `lekha.review`,
`lekha.reporting`). Both UIs share the engagement folders.

* Security: localhost only; the `Host` header must be `127.0.0.1:<port>` or
  `localhost:<port>`; every `/api/` call carries `X-Lekha-Token`, a random token per server
  run. The token is never in a served file (any local user can fetch those): the launcher
  opens `/?t=<token>` and the page keeps it in `sessionStorage` and removes it from the
  address bar. The server also writes it to `%LOCALAPPDATA%\Lekha\desktop-<port>.token`
  (elsewhere `~/.local/state/Lekha/`, mode 0600) and deletes it on exit, so a second launch
  by the same user with the same workspace reopens the running app (`lekha.api.running_app`)
  instead of failing. The port is bound exclusively (`SO_EXCLUSIVEADDRUSE` on Windows).
  `--port 0` picks a free port. The PII key travels in `X-Lekha-Key` on the
  calls that load or rebuild data and is never stored (the engagement's check value is).
* Request bodies (uploads and JSON) are limited to 1 GiB (`MAX_BODY_BYTES`); a larger,
  negative or non-numeric `Content-Length` gets 413 and the connection is closed. Larger
  files load from a folder (`load-folder`), which reads them from disk.
* Calls (all JSON; `<e>` is the engagement folder name): `GET /api/state`,
  `POST /api/workspace`, `POST /api/engagements`, `POST /api/demo` (job),
  `GET /api/jobs/<id>`, `GET /api/folder?path=`, `GET /api/e/<e>` (overview and step status),
  `GET /api/e/<e>/loads`, `POST /api/e/<e>/upload?file=&tape=&report=&sheet=&header_row=&force=`
  (raw file body), `POST /api/e/<e>/load-folder`, `GET|POST /api/e/<e>/mapping`,
  `GET /api/e/<e>/readiness`, `GET /api/e/<e>/portfolio`, `GET /api/e/<e>/lan/<lan>`,
  `GET|POST /api/e/<e>/runs` (POST starts a job), `GET /api/e/<e>/runs/<id>/checks`,
  `.../exceptions?check=&severity=&status=open|closed|<disposition>&q=&limit=`,
  `.../closure`, `POST /api/e/<e>/dispositions`, `GET|POST /api/e/<e>/exports` (the list
  includes each workbook's CSV folder, `folder: true`; open it with `exports/open`),
  `GET|POST /api/e/<e>/settings`, `POST /api/e/<e>/config/export` (writes
  `exports/config/Lekha_config_<e>_<stamp>.json`), `POST /api/e/<e>/config/import`
  (`{config, settings, mappings, review_dates}`; carries `X-Lekha-Key` because loaded reports
  are rebuilt with imported mappings), `GET /api/ping` (the page calls it every 30 s),
  `GET /api/e/<e>/sources`, `POST /api/e/<e>/find`,
  `GET|POST /api/e/<e>/sql` (POST `{query, export}`), `GET /api/system`,
  `POST /api/system/limits` (`{memory_gb, threads}`), `POST /api/system/clear`,
  `GET /api/e/<e>/exports/file?path=` (only files under `exports/`),
  `POST /api/e/<e>/exports/open` (`{path, reveal}`: opens that export, or shows it in its
  folder, on the computer the engine runs on; same path rule),
  `GET /api/e/<e>/review?run=&limit=` (`{run_id, checks: [{ref, title, status, preparer,
  reviewer, open_notes, ...}], notes, summary, team, materiality, trail (newest first),
  trail_total}`), `POST /api/e/<e>/review/sign` (`{refs, role, name, run_id, comment,
  withdraw}`), `POST /api/e/<e>/review/notes` (`{action: raise|respond|clear, ref, text, id,
  response, name, run_id}`), `GET /api/e/<e>/runs/<id>/observations` (`{materiality,
  observations}`), `GET /api/e/<e>/schedules` (`{opening_tape, closing_tape, iracp,
  disclosures, npa?, stages?}` for the saved period; the movements need two tapes). The
  overview's `steps.review` is true when every analytic run in the
  latest run is reviewed and no note is open; `GET /api/e/<e>/settings` also gives the
  computed `materiality`.
* `GET /api/state` names `recent`, the engagement changed last, which the page reopens when
  it has none open (the desktop window gets a new port, so new storage, at every start).
  `GET /api/folder?path=&recursive=1` answers `{files, exists}`; `files` are paths under
  the folder (`Jan/EAD.csv`), its own files first, and `recursive` also searches subfolders
  (hidden, `~` and system folders skipped). `load-folder` takes the same `recursive` flag
  and picks `files` by those paths; each outcome's `file` is that path. A load outcome has `needs_key` when the file
  holds PII columns and no PII key was given; its `error` then says what to do in the UI.
* Money is sent as text (`Decimal`), dates as ISO text. Long tasks (demo, check runs) are
  jobs with `done`, `total`, `current`; one task changes the workspace at a time (409 while
  busy).
* `lekha.workflow.list_engagements` lists folders with a `landing` folder only, so the
  demo's `<name>-synthetic-book` folder is not offered as an engagement.

## 6. For the synthetic data generator

- Render each report with headers drawn from `ColumnSpec.aliases` (or the standard name),
  in any case or punctuation; `tests/test_detect_and_mapping.py` proves every alias maps.
- Name files with an A24 name or variant (e.g. `POS Report 2026-12.csv`) so detection is by
  file name, or pass `report=` explicitly.
- Write amounts and dates in client styles (lakh commas, brackets, `dd-mm-yyyy`,
  `dd-MMM-yy`, Excel dates); intake handles all forms listed in section 2.
- Ground truth should be keyed by `(report slug, lan or key columns, _tape_date)`.

## Open questions

1. `birth_date` is tokenised. Age checks (DL-12) read the raw date from Bronze inside the
   query (section 5a); deriving age at Silver would remove that need.
2. A25 cites `DC-xx`, A20 uses `DCI-xx`.
3. A25 has no months-on-book column and no covered / uncovered / gross-book-value columns.
   They are kept in `dictionary/data/extensions.yaml` (EAD: `mob`, `covered_amount`,
   `uncovered_amount`, `gross_book_value`; `origin: extension`) so DL-16, DL-17 and AC-16 run.
   The build fails once A25 defines one of them; then drop it from the extensions file.
