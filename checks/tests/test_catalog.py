"""Catalog tests: every spec validates, counts match the workbook, and the
validator rejects the mistakes it is meant to catch."""
import copy
import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from check_spec.model import CheckSpec
from check_spec.report import build as build_review
from check_spec.validate import CHECKS_DIR, SCHEMA_PATH, schema_json, validate_catalog

EXPECT = {"A20": 142, "A21": 66}


@pytest.fixture(scope="module")
def result():
    return validate_catalog(expect=EXPECT)


def test_catalog_validates(result):
    assert result.errors == []
    assert len(result.specs) == 208


def test_group_counts(result):
    # Group sizes from the blueprint's implementation-mix table.
    want = {"DCI": 13, "CR": 13, "DL": 18, "AC": 16, "RR": 14, "II": 15, "NP": 24, "CL": 10,
            "BR": 11, "CT": 8, "PB": 6, "EC": 10, "EI": 7, "DT": 6, "SA": 4, "FN": 10,
            "IP": 5, "RE": 5, "RG": 8, "DS": 5}
    got = {}
    for s in result.specs.values():
        got[s.group_code] = got.get(s.group_code, 0) + 1
    assert got == want


def test_priority_split(result):
    core = {sh: sum(1 for s in result.specs.values() if s.source_sheet.value == sh and s.priority.value == "Core")
            for sh in EXPECT}
    assert core == {"A20": 78, "A21": 34}


def test_schema_file_is_current():
    assert SCHEMA_PATH.read_text() == schema_json(), "run: python -m check_spec.validate --write-schema"


def test_review_file_is_current():
    assert (CHECKS_DIR / "REVIEW.md").read_text() == build_review(), "run: python -m check_spec.report"


def _spec(name="ac_05_emi_recompute"):
    return yaml.safe_load((CHECKS_DIR / "a20" / f"{name}.yaml").read_text())


def test_rejects_unknown_field():
    d = _spec()
    d["colums"] = ["lan"]
    with pytest.raises(ValidationError):
        CheckSpec.model_validate(d)


def test_rejects_judgment_mismatch():
    d = _spec()
    d["judgment"]["automation"] = "assisted"
    with pytest.raises(ValidationError, match="judgment.required"):
        CheckSpec.model_validate(d)


def test_rejects_ready_without_severity():
    d = _spec()
    d["spec_status"] = "ready"
    with pytest.raises(ValidationError, match="severity"):
        CheckSpec.model_validate(d)


def test_rejects_wrong_impl_extension():
    d = _spec()
    d["impl"]["file"] = d["impl"]["file"].replace(".sql", ".py")
    with pytest.raises(ValidationError, match=r"\.sql"):
        CheckSpec.model_validate(d)


@pytest.fixture
def scratch(tmp_path):
    dst = tmp_path / "checks"
    for sub in ("a20", "a21", "reference"):
        shutil.copytree(CHECKS_DIR / sub, dst / sub)
    return dst


def _rewrite(path: Path, fn):
    d = yaml.safe_load(path.read_text())
    fn(d)
    path.write_text(yaml.safe_dump(d, sort_keys=False))


def test_catches_unknown_column(scratch):
    _rewrite(scratch / "a20" / "ac_05_emi_recompute.yaml", lambda d: d["columns"].append("emi_amt"))
    res = validate_catalog(scratch)
    assert any("'emi_amt' is not an A25 standard name" in e for e in res.errors)


def test_catches_unknown_report(scratch):
    _rewrite(scratch / "a20" / "ac_05_emi_recompute.yaml", lambda d: d["reports"].append({"name": "Loan Book"}))
    res = validate_catalog(scratch)
    assert any("'Loan Book'" in e for e in res.errors)


def test_catches_builds_on_cycle(scratch):
    # PB-01 builds on NP-01; make PB-03 -> PB-01 -> PB-03 a loop.
    _rewrite(scratch / "a21" / "pb_01_vintage_analysis.yaml", lambda d: d.__setitem__("builds_on", ["PB-03"]))
    res = validate_catalog(scratch)
    assert any("cycle" in e for e in res.errors)


def test_catches_missing_count(scratch):
    next((scratch / "a21").glob("ds_05_*.yaml")).unlink()
    res = validate_catalog(scratch, expect=EXPECT)
    assert any("expected 66 A21 checks" in e for e in res.errors)
