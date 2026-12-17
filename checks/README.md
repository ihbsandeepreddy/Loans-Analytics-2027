# Check catalog

The 208 analytical procedures of the audit program (sheet A20, 142 basic checks, and sheet A21, 66 advanced checks) as one YAML spec per check, plus a schema and a validator. This is the catalog the check runner (blueprint module M6) reads.

```
checks/
  a20/                 142 specs, e.g. ac_05_emi_recompute.yaml
  a21/                  66 specs, e.g. pb_02_roll_rate_matrix.yaml
  reference/
    a25_columns.yaml   snapshot of A25: 240 standard column names, types, aliases, used-in refs
    a24_reports.yaml   snapshot of A24: 42 reports, plus 3 non-report sources the checks cite
  schema/
    check_spec.schema.json   JSON Schema generated from the Pydantic model (for editors / CI)
  tooling/check_spec/
    model.py           Pydantic model of a spec (the schema)
    validate.py        catalog validator (CLI)
    generate.py        workbook -> specs + reference files
    annotations.py     hand-written entity, impl kind, judgment and params per check
    report.py          writes REVIEW.md
  tests/               pytest suite
  REVIEW.md            checks needing judgment, open parameters, dictionary gaps
```

Implementation files (`impl.file`) sit next to their spec, for example `checks/a20/ac_05_emi_recompute.sql`. All 208 checks are implemented (`impl.status: implemented`): the 142 A20 checks and the 66 A21 advanced analytics (regulatory, ECL, EIR, substantive proofs, fraud, process, portfolio behaviour, recovery, transfers and disclosures). Each A21 implementation's header states its method, the Indian regulation or Ind AS paragraph it tests, and its parameters; the golden test checks every planted A21 case is found. Every spec is still `spec_status: draft`. The engine that runs them is `lekha.checks` (`lekha check run <engagement>`); the file format, parameters and output columns are in [docs/INTERFACES.md](../docs/INTERFACES.md) section 5a. Regenerating from the workbook keeps `impl` pointing at an existing implementation file.

### A20 results on the synthetic books

Scored by `tests/test_checks_golden.py` (and on the 3,000-loan seed-2027 book):

- Every planted case is found except II-05's: a repossession sold before the Collection Report window, so the register's interest cannot be agreed to receipts (noted in the SQL header).
- DL-16, DL-17 and AC-16 run on the EAD columns kept in `src/lekha/dictionary/data/extensions.yaml` (A25 lacks them). A client EAD without them still reports *Not run*.
- On the clean book only listing and analytical checks flag anything, by design: AC-10, AC-14, BR-04 to BR-07, BR-11, CL-07, CT-03 to CT-06, DCI-12, DL-15, NP-07, NP-11. CT-06 (Benford) does not conform on synthetic amounts, which are bounded per product.

## Running

```bash
pip install -r checks/requirements.txt
cd checks/tooling
python -m check_spec.validate --expect A20=142 --expect A21=66   # validate the catalog
python -m check_spec.report                                     # refresh REVIEW.md
python -m check_spec.validate --write-schema                    # refresh the JSON Schema
cd .. && python -m pytest -q tests
```

To regenerate the specs from the workbook (it is not committed):

```bash
cd checks/tooling
python -m check_spec.generate /path/to/V2_NBFCs_Enagagement_AuditProgram_MasterFile.xlsx
```

Regenerating overwrites every spec. Once specs are reviewed and edited by hand, either stop regenerating or put the edit in `annotations.py` first.

## Spec format

It follows the example in the blueprint ("Check engine > Check spec") and adds fields for traceability and review:

| Field | From | Meaning |
|---|---|---|
| `ref`, `group`, `group_code`, `title`, `procedure` | workbook | The procedure as written in A20/A21 |
| `source_sheet`, `source_row` | workbook | Where it came from |
| `priority`, `frequency`, `assertions` | workbook | Enums: Core/Optional; six frequencies; OCC, COM, ACC, COF, CLS, EXS, R&O, VAL |
| `reports[]` (`name`, `periods`) | workbook | A24 report names; `periods` is `current`, `previous` or `history` (from qualifiers like "(previous and current)"); `ALL` means every report |
| `data_source_raw` | workbook | The original Data Source text |
| `columns` | workbook | A25 standard names from "Columns Used" |
| `supporting_columns` | A25 | Columns whose A25 "Used In" names this check but A20/A21 does not list (e.g. `max_ltv_pct` for AC-04) |
| `derived_columns`, `new_columns`, `column_selectors` | workbook | Names not in A25: computed metrics (`mob`, `npa_pct`), columns A25 should gain (`collateral_id`), or `type:Date` |
| `builds_on` | A21 | A20/A21 refs this check extends; the runner orders by it. `ALL` = after every check |
| `related` | procedure text | Other refs the procedure mentions |
| `params` | annotations | `{default, unit, source, note}`; `source` is workbook, regulation, policy, materiality, auditor or dictionary. `null` default = must be set per engagement |
| `severity` | to do | `high` / `medium` / `low` rule expressions; empty in drafts |
| `impl` (`kind`, `file`, `status`) | annotations | `sql` or `python`, planned file path |
| `entity` | annotations | What an exception is raised against: `lan`, `customer`, `receipt`, `pool`, `segment`, ... |
| `amount_at_risk` | derived | Column used for materiality of exceptions |
| `judgment` | annotations | See below |
| `spec_status` | | `draft` -> `reviewed` -> `ready` |

### Judgment flag

Every spec says how far the data alone can conclude:

- `full`: a deterministic rule; an exception is an exception.
- `parameterised`: deterministic once client policy or materiality values are entered.
- `assisted`: analytics give leads or a view, and the auditor concludes.
- `manual_heavy`: the conclusion rests on evidence outside the data (approvals, agreements, walkthroughs).

`assisted` and `manual_heavy` set `judgment.required: true` and must give `reasons` and a `note` saying what the auditor decides. Current split: 56 full, 76 parameterised, 69 assisted, 7 manual_heavy, so 76 checks need judgment. The list is in [REVIEW.md](REVIEW.md).

### What the validator checks

- Each file against the Pydantic model (unknown keys rejected).
- File name matches `ref` and `title`; folder matches `source_sheet`.
- Every column is an A25 standard name; derived or new columns are not.
- Every report is in `reference/a24_reports.yaml`; non-A24 sources are warned.
- `builds_on` and `related` refs exist; A21 checks build on something; no cycles.
- `amount_at_risk` is one of the check's columns and an Amount type.
- A `ready` spec has a severity rule, a value for every param and an implemented impl file.
- With `--expect`, the count per sheet.

## Workbook issues found

- A21 "Builds On" and A25 "Used In" still use the old `DC-` prefix; normalised to `DCI-`.
- 8 columns the checks use are not in A25 and 3 cited sources are not A24 reports.
- For 33 checks, A25 "Used In" does not name the check for a column the check lists.

Details are in [REVIEW.md](REVIEW.md).
