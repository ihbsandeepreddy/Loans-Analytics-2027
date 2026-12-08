# Module interfaces

This file is the contract between the foundation (dictionary, storage, intake) and the
modules built on top of it: the synthetic data generator, the check catalog and runner,
Gold models, review, reporting and UI. Modules talk only through these tables and Python
entry points.

## 1. Dictionary (A24 + A25)

Source: sheets A24 and A25 of the audit-program workbook, compiled into
`src/lekha/dictionary/data/dictionary.yaml` (generated, committed).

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
| Date | `DATE` (`TIMESTAMP` for `*_timestamp`) | One format detected per column (day-first wins ties); same field order with other separators; ISO; Excel serials. Years outside 1900-2100 rejected |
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
  results/run_id=<uuid>/exceptions.parquet, check_runs.parquet      (check engine)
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

## 6. For the synthetic data generator

- Render each report with headers drawn from `ColumnSpec.aliases` (or the standard name),
  in any case or punctuation; `tests/test_detect_and_mapping.py` proves every alias maps.
- Name files with an A24 name or variant (e.g. `POS Report 2026-12.csv`) so detection is by
  file name, or pass `report=` explicitly.
- Write amounts and dates in client styles (lakh commas, brackets, `dd-mm-yyyy`,
  `dd-MMM-yy`, Excel dates); intake handles all forms listed in section 2.
- Ground truth should be keyed by `(report slug, lan or key columns, _tape_date)`.

## Open questions

1. `birth_date` is tokenised, so age-based checks need age derived before tokenisation (a
   Gold-stage decision).
2. A25 cites `DC-xx`, A20 uses `DCI-xx`.
