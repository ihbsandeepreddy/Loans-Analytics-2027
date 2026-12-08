# Working on Lekhāparīkṣā

- Python >= 3.11, DuckDB, PyArrow, Pydantic. Install with `pip install -e ".[dev]"`.
- Before pushing: `ruff check src tests && ruff format --check src tests && pytest`.
- Contracts between modules are in `docs/INTERFACES.md`. Change them only on purpose and
  update that file in the same PR.
- `src/lekha/dictionary/data/dictionary.yaml` is generated. Never edit it by hand; rebuild
  with `lekha dictionary build --workbook <xlsx>`.
- Money is `DECIMAL(18,2)`, never float. Rates are percent (12.5 = 12.5%).
- Layer files are immutable; write new versions, never overwrite.
- Never commit client data, `.parquet`, `.duckdb` or `.xlsx` files. Tests use synthetic data.
- DuckDB 2.x: finish every `con.execute(...)` that returns rows with `fetchall()` before the
  next statement, and use `lambda x: ...` or list comprehensions instead of `x -> ...`.
