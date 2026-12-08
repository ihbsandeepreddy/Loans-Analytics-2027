import random

import pytest

from lekha.intake.detect import DetectionError, detect_report
from lekha.intake.mapping import loaded_columns, map_headers, read_confirmed, write_mapping_file


def test_detect_by_filename(dictionary):
    assert detect_report(dictionary, "LTF_POS Report_Dec26.csv", ["x"]).report == "ead"
    assert detect_report(dictionary, "Loan Book 2026.xlsx", ["x"]).report == "loan_master"
    # Longest name wins: "Repayment Schedule" over the Collection Report variant "Repayment Report".
    d = detect_report(dictionary, "repayment schedule.csv", ["Loan Account No"])
    assert d.report == "repayment_schedule"
    assert d.method == "filename"


def test_detect_filename_tie_broken_by_headers(dictionary):
    # A24 lists "Employee Master" under both Related Party List and HR Master.
    hr = detect_report(dictionary, "employee master.csv", ["Maker ID", "Employee Name", "Branch"])
    rp = detect_report(dictionary, "employee master.csv", ["PAN", "Related Party Name"])
    assert {hr.report, rp.report} == {"hr_master", "related_party_list"}
    assert hr.report != rp.report


def test_detect_by_headers(dictionary):
    ead = dictionary.report("ead")
    headers = [c.aliases[0] if c.aliases else c.name for c in ead.columns]
    d = detect_report(dictionary, "upload_123.csv", headers)
    assert (d.report, d.method) == ("ead", "headers")


def test_detect_ambiguous_raises(dictionary):
    with pytest.raises(DetectionError) as exc:
        detect_report(dictionary, "upload_123.csv", ["Loan Account No"])
    assert exc.value.candidates


def test_detect_explicit(dictionary):
    assert detect_report(dictionary, "x.csv", [], explicit="GL/TB").report == "gl_tb"


def test_every_alias_of_every_report_maps_exactly(dictionary):
    """Scrambled client headers (random alias, random case and punctuation) map back."""
    rnd = random.Random(7)
    for r in dictionary.reports:
        headers, expected = [], {}
        for c in r.columns:
            h = rnd.choice([c.name, *c.aliases])
            h = rnd.choice([h, h.upper(), h.lower(), h.replace(" ", "_"), h + "."])
            headers.append(h)
            expected[h] = c.name
        m = map_headers(dictionary, r, headers)
        assert {x.source: x.standard for x in m} == expected, r.name
        assert all(x.method == "exact" for x in m), r.name


def test_mapping_methods(dictionary):
    lm = dictionary.report("loan_master")
    m = {
        x.source: x
        for x in map_headers(
            dictionary,
            lm,
            ["Loan Account No", "Disbursmnt Date", "Outstanding", "Internal Note", "Branch"],
        )
    }
    assert m["Loan Account No"].method == "exact"
    assert m["Disbursmnt Date"].method == "fuzzy"
    assert m["Disbursmnt Date"].standard == "disbursement_date"
    assert m["Outstanding"].method == "other_report"  # an EAD column
    assert m["Internal Note"].method == "unmapped"
    assert loaded_columns(list(m.values())) == {"lan": "Loan Account No", "branch_code": "Branch"}


def test_conflict_and_confirmed(dictionary):
    lm = dictionary.report("loan_master")
    m = map_headers(dictionary, lm, ["Loan No", "LAN", "Disbursmnt Date", "Internal Note"])
    assert [x.method for x in m[:2]] == ["conflict", "conflict"]
    assert "lan" not in loaded_columns(m)

    confirmed = {"LAN": "lan", "Disbursmnt Date": "disbursement_date", "Internal Note": None}
    m = map_headers(
        dictionary, lm, ["Loan No", "LAN", "Disbursmnt Date", "Internal Note"], confirmed
    )
    assert [x.method for x in m] == ["conflict", "confirmed", "confirmed", "ignored"]
    assert loaded_columns(m) == {"lan": "LAN", "disbursement_date": "Disbursmnt Date"}

    with pytest.raises(ValueError, match="not a Loan Master column"):
        map_headers(dictionary, lm, ["X"], {"X": "outstanding_principal"})


def test_mapping_file_keeps_confirmed(dictionary, tmp_path):
    lm = dictionary.report("loan_master")
    path = tmp_path / "loan_master.yaml"
    path.write_text("report: loan_master\nconfirmed:\n  Loan A/c: lan\n", encoding="utf-8")
    m = map_headers(dictionary, lm, ["Loan A/c", "Disbursmnt Date"], read_confirmed(path))
    write_mapping_file(path, "loan_master", m)
    assert read_confirmed(path) == {"Loan A/c": "lan"}
    assert "Disbursmnt Date" in path.read_text(encoding="utf-8")
