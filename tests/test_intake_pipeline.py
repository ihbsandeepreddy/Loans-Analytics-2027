import os
import stat
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from lekha.intake import PiiKeyMissing, ingest_file, make_token, restandardise
from lekha.storage import LayerWriteError, Manifest, open_catalog, write_query

from .conftest import PII_KEY, write_csv

TAPE = date(2026, 12, 31)


def loan_book(tmp_path, name="Loan Book Dec26.csv", extra_rows=()):
    return write_csv(
        tmp_path / name,
        [
            "Sample NBFC - Loan Book as on 31-12-2026",
            "",
            "Loan Account No,Cust ID,Product,Branch,Disb Date,Loan Amount,ROI,Tenure,EMI,Remarks X",
            'L001,C1,twl,MUM01,05-11-2026,"1,00,000.00",12.5%,24,"4,730.73",ok',
            "L002,C2,PL,MUM01,06/11/2026,(500),11,12,45,",
            "L003,C3,PL,DEL01,31-02-2026,2000,11,12,180,bad date",
            "L004,C4,PL,DEL01,07-11-2026,abc,11,12.5,180,bad amount and tenure",
            ",C5,PL,DEL01,07-11-2026,100,11,12,10,blank key",
            "L001,C1,TWL,MUM01,05-11-2026,100000,12.5,24,4730.73,duplicate key",
            *extra_rows,
            "Grand Total,,,,,1,02,100.00,,,,",
        ],
    )


def test_ingest_csv_end_to_end(tmp_path, engagement):
    rec = ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    assert rec.report == "loan_master"
    assert rec.status == "silver"
    assert rec.header_row == 3
    assert rec.rows_bronze == 7
    assert rec.rows_silver + rec.rows_rejected == rec.rows_bronze
    assert rec.rows_silver == 3  # L001, L002, L001 again
    assert rec.rows_rejected == 4  # bad date, bad amount/tenure, blank key, total row
    assert rec.duplicate_keys == 2
    assert rec.date_formats == {"disbursement_date": "%d-%m-%Y"}
    assert rec.control_totals["disbursed_amount"] == Decimal("199500.00")
    assert "sanction_date" in rec.missing_required

    con = open_catalog(engagement)
    rows = con.execute(
        "SELECT lan, product_code, disbursement_date, disbursed_amount, roi_pct, tenure_months,"
        " _row_no, _source_file FROM silver_loan_master ORDER BY _row_no"
    ).fetchall()
    assert rows[0] == (
        "L001",
        "TWL",
        date(2026, 11, 5),
        Decimal("100000.00"),
        Decimal("12.5"),
        24,
        4,
        "Loan Book Dec26.csv",
    )
    assert rows[1][2:4] == (date(2026, 11, 6), Decimal("-500.00"))

    rej = dict(con.execute("SELECT _row_no, _reasons FROM rejects_loan_master").fetchall())
    assert rej[6] == ["disbursement_date: not a valid Date"]
    assert sorted(rej[7]) == [
        "disbursed_amount: not a valid Amount",
        "tenure_months: not a valid Integer",
    ]
    assert rej[8] == ["lan: key is blank"]
    assert rej[10] == ["lan: looks like a total row"]
    # Every typed column of the dictionary is in the view, even ones the client lacked.
    cols = {r[0]: r[1] for r in con.execute("DESCRIBE silver_loan_master").fetchall()}
    assert cols["sanction_amount"] == "DECIMAL(18,2)"
    assert cols["_tape_date"] == "DATE"
    con.close()


def test_landing_copy_is_read_only_and_hashed(tmp_path, engagement):
    rec = ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    landed = engagement.absolute(rec.landing_path)
    assert landed.read_bytes() == (tmp_path / "Loan Book Dec26.csv").read_bytes()
    assert not os.stat(landed).st_mode & stat.S_IWUSR
    assert landed.name.startswith(rec.sha256[:12])


def test_reingest_same_file_is_idempotent(tmp_path, engagement):
    a = ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    b = ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    assert a.load_id == b.load_id
    assert len(Manifest.read(engagement).loads) == 1


def test_new_file_supersedes_old_for_same_date(tmp_path, engagement):
    a = ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    b = ingest_file(
        engagement,
        loan_book(tmp_path, extra_rows=["L009,C9,PL,DEL01,08-11-2026,10,11,12,1,"]),
        TAPE,
        pii_key=PII_KEY,
    )
    m = Manifest.read(engagement)
    assert m.get(a.load_id).superseded_by == b.load_id
    assert [r.load_id for r in m.current_loads("loan_master")] == [b.load_id]
    assert engagement.absolute(a.silver_path).exists()  # old files are kept
    con = open_catalog(engagement)
    assert con.execute("SELECT count(*) FROM silver_loan_master").fetchall()[0][0] == 4
    assert con.execute("SELECT count(*) FROM loads").fetchall()[0][0] == 2
    con.close()


def test_two_tapes_union_in_one_view(tmp_path, engagement):
    ingest_file(engagement, loan_book(tmp_path), date(2026, 11, 30), pii_key=PII_KEY)
    ingest_file(engagement, loan_book(tmp_path), TAPE, pii_key=PII_KEY)
    con = open_catalog(engagement)
    got = con.execute(
        "SELECT _tape_date, count(*) FROM silver_loan_master GROUP BY 1 ORDER BY 1"
    ).fetchall()
    assert got == [(date(2026, 11, 30), 3), (TAPE, 3)]
    con.close()


def _xlsx(path, title, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


def test_ingest_xlsx_with_excel_dates(tmp_path, engagement):
    p = _xlsx(
        tmp_path / "POS Report Dec.xlsx",
        "POS",
        [
            ["Portfolio report"],
            ["Loan Account No", "As On Date", "POS", "DPD", "ECL Stage", "Provision"],
            ["L001", date(2026, 12, 31), 95000.25, 0, "stage 1", 380.1],
            ["L002", date(2026, 12, 31), 400, 95, "Stage 3", 400],
        ],
    )
    rec = ingest_file(engagement, p, TAPE)
    assert (rec.report, rec.sheet, rec.rows_silver, rec.rows_rejected) == ("ead", "POS", 2, 0)
    con = open_catalog(engagement)
    assert con.execute(
        "SELECT lan, as_on_date, outstanding_principal, dpd, stage FROM silver_ead ORDER BY lan"
    ).fetchall()[0] == ("L001", TAPE, Decimal("95000.25"), 0, "STAGE 1")
    con.close()


def test_pii_is_tokenised_consistently_across_reports(tmp_path, engagement):
    cm = write_csv(
        tmp_path / "CIF Master.csv",
        [
            "Cust ID,Borrower Name,PAN No,DOB,Mobile,Email ID,Bank A/c",
            "C1,ramesh  kumar,abcde1234f,01-02-1990,+91 98765 43210,R@X.COM,0012345",
        ],
    )
    rp = write_csv(
        tmp_path / "Related Party Register.csv",
        [
            "PAN,Related Party Name,Relationship",
            "ABCDE1234F,Ramesh Kumar,Director",
        ],
    )
    a = ingest_file(engagement, cm, TAPE, pii_key=PII_KEY)
    b = ingest_file(engagement, rp, TAPE, pii_key=PII_KEY)
    assert (a.report, b.report) == ("customer_master", "related_party_list")
    con = open_catalog(engagement)
    row = con.execute(
        "SELECT customer_name, pan, birth_date, mobile_no, email FROM silver_customer_master"
    ).fetchall()[0]
    assert row == (
        make_token(PII_KEY, "RAMESH KUMAR"),
        make_token(PII_KEY, "ABCDE1234F"),
        make_token(PII_KEY, "1990-02-01"),
        make_token(PII_KEY, "9876543210"),
        make_token(PII_KEY, "r@x.com"),
    )
    joined = con.execute(
        "SELECT count(*) FROM silver_customer_master c JOIN silver_related_party_list r USING (pan)"
    ).fetchall()[0][0]
    assert joined == 1
    # No clear-text PII anywhere in Silver.
    silver = engagement.absolute(a.silver_path).read_bytes()
    assert b"ABCDE1234F" not in silver.upper() and b"RAMESH" not in silver.upper()
    con.close()


def test_pii_requires_key(tmp_path, engagement):
    cm = write_csv(tmp_path / "CIF Master.csv", ["Cust ID,PAN No", "C1,ABCDE1234F"])
    with pytest.raises(PiiKeyMissing):
        ingest_file(engagement, cm, TAPE)


def test_missing_key_column_needs_mapping_then_confirm(tmp_path, engagement):
    p = write_csv(
        tmp_path / "Loan Book.csv",
        [
            "Loan Acct Number,Disbursmnt Date,Loan Amount",
            "L1,05-11-2026,100",
            "L2,06-11-2026,200",
        ],
    )
    rec = ingest_file(engagement, p, TAPE)
    assert rec.status == "needs_mapping"
    assert rec.silver_path is None
    mapping_file = engagement.mapping_path("loan_master")
    text = mapping_file.read_text(encoding="utf-8")
    assert "Loan Acct Number" in text and "Disbursmnt Date" in text

    # The auditor confirms the mappings, then Silver is rebuilt from Bronze.
    mapping_file.write_text(
        "report: loan_master\nconfirmed:\n  Loan Acct Number: lan\n"
        "  Disbursmnt Date: disbursement_date\n",
        encoding="utf-8",
    )
    rec2 = restandardise(engagement, rec.load_id)
    assert (rec2.status, rec2.rows_silver, rec2.silver_version) == ("silver", 2, 1)
    con = open_catalog(engagement)
    assert con.execute(
        "SELECT lan, disbursement_date FROM silver_loan_master ORDER BY lan"
    ).fetchall() == [("L1", date(2026, 11, 5)), ("L2", date(2026, 11, 6))]
    con.close()

    rec3 = restandardise(engagement, rec.load_id)
    assert rec3.silver_version == 2
    assert rec3.silver_path.endswith(".v2.parquet")


def test_catalog_has_typed_empty_views_for_every_report(engagement, dictionary):
    con = open_catalog(engagement)
    for r in dictionary.reports:
        assert con.execute(f'SELECT count(*) FROM "silver_{r.slug}"').fetchall()[0][0] == 0
    cols = {x[0]: x[1] for x in con.execute("DESCRIBE silver_ead").fetchall()}
    assert cols["outstanding_principal"] == "DECIMAL(18,2)"
    con.close()


def test_layer_files_are_written_once(engagement, con):
    p = engagement.root / "silver" / "x" / "part-1.parquet"
    assert write_query(con, "SELECT 1 AS a", p) == 1
    with pytest.raises(LayerWriteError):
        write_query(con, "SELECT 2 AS a", p)


def test_report_date_column_is_not_replaced_by_folder_partition(engagement, tmp_path):
    """Bronze and Silver sit under ``as_on_date=<tape>`` folders; reading them must not let
    that folder name override a raw ``as_on_date`` column (hive partitioning)."""
    from datetime import date

    from lekha.intake import ingest_file
    from lekha.storage import open_catalog

    f = write_csv(
        tmp_path / "Portfolio.csv",
        ["Loan Account No,as_on_date,Outstanding", "L1,15-07-2026,100", "L2,15-07-2026,200"],
    )
    rec = ingest_file(engagement, f, date(2026, 7, 31), report="EAD", pii_key=PII_KEY)
    assert rec.status == "silver" and rec.rows_rejected == 0
    c = open_catalog(engagement)
    got = c.execute("SELECT DISTINCT as_on_date FROM silver_ead").fetchall()
    c.close()
    assert got == [(date(2026, 7, 15),)]


@pytest.mark.parametrize("key", [b"k", b"x" * 64, b"y" * 100, "pässwörd".encode()])
def test_tokens_made_in_duckdb_match_make_token(key):
    import duckdb

    from lekha.intake.standardise import make_token, register_tokeniser

    con = duckdb.connect()
    register_tokeniser(con, key)
    vals = ["L001", "ÉLAN ß 123", "", "x" * 500, None]
    got = [
        r[0] for r in con.execute("SELECT lekha_token(v) FROM unnest(?) t(v)", [vals]).fetchall()
    ]
    assert got == [None if v is None else make_token(key, v) for v in vals]
