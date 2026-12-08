from lekha_synth import spec


def test_workbook_extract_counts():
    assert len(spec.reports()) == 42
    a25 = [c for c in spec.columns() if c not in spec.extensions()]
    assert len(a25) == 397
    assert len({c["column"] for c in a25}) == 240
    # columns A25 lacks, kept in lekha's dictionary extensions (EAD only)
    assert {(c["report"], c["column"]) for c in spec.extensions()} == {
        ("EAD", "mob"), ("EAD", "covered_amount"), ("EAD", "uncovered_amount"),
        ("EAD", "gross_book_value")}
    procs = spec.procedures()
    assert sum(p["sheet"] == "A20" for p in procs) == 142
    assert sum(p["sheet"] == "A21" for p in procs) == 66


def test_every_a25_report_is_an_a24_report():
    assert {c["report"] for c in spec.columns()} == set(spec.report_names())


def test_every_report_has_every_a25_column(books):
    clean = books[0]
    assert list(clean) == spec.report_names()
    for rep, df in clean.items():
        assert list(df.columns) == [c["column"] for c in spec.report_columns(rep)], rep


def test_reports_are_populated(books):
    clean = books[0]
    empty = [r for r, df in clean.items() if len(df) == 0 and r != "Exception Log"]
    assert not empty
