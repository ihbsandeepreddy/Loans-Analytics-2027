import os
from collections import Counter
from datetime import date
from decimal import Decimal

import openpyxl
import pyarrow as pa
import pytest
from pydantic import ValidationError

from lekha.dictionary import PII_COLUMNS, Required, normalise_header, slugify
from lekha.dictionary.builder import DictionaryError, read_workbook, to_yaml, validate


def test_committed_dictionary_matches_workbook_counts(dictionary):
    """Counts taken from sheets A24 and A25 of the audit-program workbook."""
    assert len(dictionary.reports) == 42
    rows = [c for r in dictionary.reports for c in r.columns]
    assert len(rows) == 397
    assert len(dictionary.standard_columns) == 240
    assert Counter(c.data_type.value for c in rows) == {
        "Amount": 106,
        "Text": 105,
        "Date": 70,
        "Code": 58,
        "Rate": 27,
        "Integer": 22,
        "Flag": 9,
    }
    assert Counter(c.required.value for c in rows) == {"N": 200, "Y": 129, "Key": 68}
    assert dictionary.reports[0].name == "Data Extraction Log"
    assert dictionary.reports[-1].name == "Exception Log"


def test_committed_dictionary_is_valid(dictionary):
    validate(dictionary)  # raises on alias or type conflicts


def test_every_report_has_columns_and_a_key(dictionary):
    for r in dictionary.reports:
        assert r.columns, r.name
        assert r.key_columns, r.name


def test_lookup_by_name_slug_and_odd_names(dictionary):
    assert dictionary.report("GL/TB").slug == "gl_tb"
    assert dictionary.report("gl_tb").name == "GL/TB"
    assert dictionary.report("Product Master / Rate Grid").slug == "product_master_rate_grid"
    with pytest.raises(KeyError):
        dictionary.report("Nope")


def test_pii_tags(dictionary):
    tagged = {c.name for c in dictionary.standard_columns.values() if c.pii}
    assert tagged == set(PII_COLUMNS)
    assert dictionary.report("customer_master").column("pan").physical_type == "VARCHAR"
    assert dictionary.standard_columns["birth_date"].physical_type == "VARCHAR"  # tokenised


def test_alias_index(dictionary):
    assert dictionary.alias_index["loan account no"] == "lan"
    assert dictionary.alias_index["ecl pct"] != dictionary.alias_index["ecl"]


def test_normalise_header():
    assert normalise_header(" Loan  Account No. ") == "loan account no"
    assert normalise_header("LOAN_ACCOUNT_NO") == "loan account no"
    assert normalise_header("ECL %") == "ecl pct"
    assert slugify("Insurer / Dealer Statements") == "insurer_dealer_statements"


def test_arrow_schema_and_pydantic_model(dictionary):
    ead = dictionary.report("EAD")
    schema = ead.arrow_schema()
    assert schema.field("lan").type == pa.string()
    assert schema.field("as_on_date").type == pa.date32()
    assert schema.field("outstanding_principal").type == pa.decimal128(18, 2)
    assert schema.field("dpd").type == pa.int32()
    Row = ead.pydantic_model()
    row = Row(lan="L1", as_on_date=date(2026, 12, 31), outstanding_principal=Decimal("10.00"))
    assert row.dpd is None
    with pytest.raises(ValidationError):
        Row(as_on_date=date(2026, 12, 31))  # Key column lan missing


def _workbook(path, a25_rows):
    wb = openpyxl.Workbook()
    a24 = wb.active
    a24.title = "A24"
    a24.append([None, "Title row"])
    a24.append([])
    a24.append([None, "Report (standard name)", "Purpose", "Common Report Names (client variants)"])
    a24.append([None, "Loan Master", "Static terms", "Loan Book, Loan Details"])
    a24.append([None, "EAD", "Exposure", "POS Report"])
    a25 = wb.create_sheet("A25")
    a25.append(
        [
            None,
            "Report",
            "Standard Column Name",
            "Data Type",
            "Description",
            "Common Aliases (client variants)",
            "Required (Key / Y / N)",
            "Scope",
            "Used In (Procedure Refs)",
        ]
    )
    for r in a25_rows:
        a25.append([None, *r])
    a25.append([])
    a25.append([None, "Notes"])
    a25.append([None, "1. Some note that must not become a column"])
    wb.save(path)
    return path


GOOD = [
    ("Loan Master", "lan", "Text", "Loan no", "Loan Account No, Loan ID", "Key", "Both", "DC-01"),
    ("Loan Master", "pan", "Text", "PAN", "PAN No", "N", "Basic", "DC-05"),
    ("EAD", "lan", "Text", "Loan no", "Loan Account No, Loan ID", "Key", "Both", "DC-01"),
    ("EAD", "outstanding_principal", "Amount", "POS", "POS, Outstanding", "Y", "Both", "CR-01"),
]


def test_builder_reads_a_workbook(tmp_path):
    d = read_workbook(_workbook(tmp_path / "w.xlsx", GOOD))
    assert [r.slug for r in d.reports] == ["loan_master", "ead"]
    lm = d.report("Loan Master")
    assert lm.name_variants == ("Loan Book", "Loan Details")
    assert lm.column("lan").required is Required.KEY
    assert lm.column("lan").aliases == ("Loan Account No", "Loan ID")
    assert lm.column("pan").pii
    assert d.report("EAD").column("outstanding_principal").procedure_refs == ("CR-01",)
    assert "physical_type: DECIMAL(18,2)" in to_yaml(d)


def test_builder_rejects_alias_conflicts(tmp_path):
    bad = [*GOOD, ("EAD", "dpd", "Integer", "DPD", "POS", "Y", "Both", "NP-01")]
    with pytest.raises(DictionaryError, match="alias 'pos'"):
        read_workbook(_workbook(tmp_path / "w.xlsx", bad))


def test_builder_rejects_type_conflicts(tmp_path):
    bad = [*GOOD, ("EAD", "pan", "Code", "PAN", "PAN No", "N", "Basic", "DC-05")]
    with pytest.raises(DictionaryError, match="pan: type"):
        read_workbook(_workbook(tmp_path / "w.xlsx", bad))


def test_builder_rejects_unknown_report(tmp_path):
    bad = [*GOOD, ("Mystery Report", "x", "Text", "", "", "N", "Basic", "")]
    with pytest.raises(DictionaryError, match="missing from A24"):
        read_workbook(_workbook(tmp_path / "w.xlsx", bad))


@pytest.mark.skipif(not os.environ.get("LEKHA_WORKBOOK"), reason="set LEKHA_WORKBOOK to run")
def test_committed_yaml_is_up_to_date_with_workbook(dictionary):
    assert read_workbook(os.environ["LEKHA_WORKBOOK"]).reports == dictionary.reports
