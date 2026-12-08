# Synthetic NBFC loan book (`lekha_synth`)

Generates a complete, fake NBFC loan book for testing Lekhāparīkṣā: all **42 A24 reports**
with every **A25 column**, written the way a client would send them, plus a **truth file of
planted exceptions** so each A20/A21 check can be proven to find exactly what it should.
No real data is used or needed (blueprint assumption A4).

```bash
cd synthetic
pip install -r requirements.txt
python -m lekha_synth --loans 3000 --seed 2027 --out out/client_a
python -m lekha_synth --loans 3000 --seed 2027 --profile client_b --out out/client_b   # same book, different client style
python -m pytest -q tests
```

A 3,000-loan book takes about 20 seconds and writes 67 files (24 MB).

## What it does

1. **Simulate** (`simulate.py`). Seeded NumPy creates branches, dealers, employees, related
   parties and customers, then loans across six products (two-wheeler, CV, personal,
   home, LAP, microfinance) disbursed from Jan 2023 to the period end. Each loan is run
   through its life instalment by instalment: NACH presentations and bounces, late and
   partial payments, roll into arrears, cure, NPA and upgrade (IRACP, borrower-level),
   foreclosure with charges per RBI rules, one-time settlement, repossession and sale,
   write-off, and direct assignment. Month-end tapes (EAD, NPA, Interest, CIC, EIR) are
   produced for every month in the review window (default 1 Jul to 31 Dec 2026, six tapes).
2. **Report** (`reports.py`). The same simulated truth is written out as each A24 report,
   in A25 standard names and types, so the reports agree with each other.
3. **Plant** (`anomalies.py`). About 200 known exceptions are planted for about 139 A20/A21
   checks, each on a fresh LAN or customer, and recorded in `truth/anomalies.csv`.
4. **Render** (`render.py`). Each report is written with a client file name from the A24
   variants, headers drawn from the A25 aliases (in one of four casing styles), and its own
   date format, amount style (plain, lakh commas, brackets, `Dr`/`Cr` on GL balances), flag
   style (Y/N, Yes/No, 1/0, TRUE/FALSE) and file type (CSV, XLSX, pipe-delimited TXT).
   Monthly reports are split into one file per tape.

## Output

```
out/
  client_files/              what the client sends (e.g. "Portfolio Report_20261231.csv")
  truth/
    anomalies.csv            planted cases: case_id, check_ref, report, report_slug,
                             entity_type, entity_id, as_on_date, description
    touched.csv              entities planting changed besides the recorded case (knock-ons)
    coverage.csv             all 208 procedures: planted or not, and why not
    header_map.csv           client header -> standard column, per report
    render_profile.json      file name, format, date/amount/flag style per report
    standard/<slug>.parquet  the planted book in standard names (what intake should produce)
    clean/<slug>.parquet     the book before planting (with --keep-clean)
  manifest.json              config, row counts, SHA-256 of every client file
```

`report_slug` follows the foundation's slug rule (`GL/TB` -> `gl_tb`), so truth rows join
to Silver tables by `(report_slug, entity_id, as_on_date)`.

## How it is tested

`lekha_synth/validate.py` holds reference versions of 79 checks. They are not the app's
check engine; they prove the generator:

* **Clean book, zero findings.** Every reference check returns nothing on the clean book,
  across several seeds and sizes (`tests/test_clean_book.py`).
* **Every planted case is found** by its reference check (`tests/test_planted.py`).
* **Nothing unexplained.** Every finding on the planted book is a planted case or an
  entity a planter touched (for example a GL total that a planted EAD change moves).
* **Lossless rendering.** Reading the client files back with the header map and render
  profile reproduces `truth/standard` exactly (`tests/test_render.py`).
* **Deterministic.** The same seed gives the same files.

## Coverage

| | Planted | Not planted |
|---|---|---|
| A20 (142) | 115 | 27 |
| A21 (66) | 24 | 42 |

`truth/coverage.csv` gives the reason for each check not planted. In short: listing and
statistical checks run on the natural data (early defaults, quick closures, Benford,
outliers, concentration), and portfolio and model checks are tested by recompute against the
clean book (vintage, roll rates, ECL back-tests, EIR amortisation, ALM, disclosures).
The EAD also carries the four columns A25 lacks (`mob`, `covered_amount`,
`uncovered_amount`, `gross_book_value`, from `spec/a25_extensions.json`, a copy of lekha's
`dictionary/data/extensions.yaml`), so DL-16, DL-17 and AC-16 are planted too.

## Conventions

The clean book follows the accounting rules in [CONVENTIONS.md](CONVENTIONS.md). A check
that disagrees with one of them on clean data is either wrong or needs a parameter.

## Updating the spec

The generator reads JSON copies of A20, A21, A24 and A25 in `lekha_synth/spec/`. When the
workbook changes, run `python tools/extract_spec.py <workbook.xlsx>` and re-run the tests.
