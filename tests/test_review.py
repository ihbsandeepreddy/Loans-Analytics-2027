"""Sign-offs, review notes, the audit trail and materiality (no client data)."""

from __future__ import annotations

import pytest

from lekha import settings as cfg
from lekha import signoff
from lekha.reporting.observations import CRITERIA, materiality


def test_preparer_then_a_different_reviewer(engagement):
    e = engagement
    r = signoff.sign(e, ["NP-01"], "reviewer", "AK", "run1")
    assert r["refused"] == {"NP-01": "needs the preparer's sign-off on this run first"}
    assert signoff.sign(e, ["NP-01", "EC-01"], "preparer", "SR", "run1")["signed"] == [
        "NP-01",
        "EC-01",
    ]
    r = signoff.sign(e, ["NP-01"], "reviewer", " sr ", "run1")
    assert "different person" in r["refused"]["NP-01"]
    assert signoff.sign(e, ["NP-01"], "reviewer", "AK", "run1")["signed"] == ["NP-01"]
    st = signoff.state(e, "run1")
    assert st["NP-01"]["reviewer"]["name"] == "AK" and not st["NP-01"]["reviewer"]["stale"]
    assert st["EC-01"]["reviewer"] is None
    # A later run makes the sign-offs stale.
    assert signoff.state(e, "run2")["NP-01"]["preparer"]["stale"]
    assert signoff.summary(e, ["NP-01", "EC-01"], "run1") == {
        "analytics": 2,
        "prepared": 2,
        "reviewed": 1,
        "open_notes": 0,
    }
    # Withdrawing the preparation withdraws the review too.
    signoff.unsign(e, ["NP-01"], "preparer", "SR", "re-perform")
    assert signoff.state(e, "run1")["NP-01"] == {
        "preparer": None,
        "reviewer": None,
        "open_notes": 0,
    }


def test_open_note_blocks_the_review(engagement):
    e = engagement
    signoff.sign(e, ["EC-01"], "preparer", "SR", "run1")
    n = signoff.raise_note(e, "EC-01", "Agree the PD rates to the approved model", "AK", "run1")
    r = signoff.sign(e, ["EC-01"], "reviewer", "AK", "run1")
    assert r["refused"] == {"EC-01": "1 open review note(s)"}
    signoff.respond_note(e, n["id"], "Agreed to board-approved model v3", "SR")
    signoff.clear_note(e, n["id"], "AK")
    (note,) = signoff.notes(e)
    assert note["status"] == "cleared" and note["response"].startswith("Agreed")
    assert signoff.sign(e, ["EC-01"], "reviewer", "AK", "run1")["signed"] == ["EC-01"]
    with pytest.raises(KeyError):
        signoff.clear_note(e, "nope", "AK")
    with pytest.raises(ValueError):
        signoff.raise_note(e, "EC-01", "   ", "AK", "run1")


def test_the_trail_is_append_only_and_survives_a_torn_line(engagement):
    e = engagement
    signoff.log(e, "exported", kind="xlsx")
    with signoff.trail_path(e).open("a", encoding="utf-8") as f:
        f.write('{"id": "torn", "at"')  # a power cut mid-write
    signoff.log(e, "settings_saved")
    evs = signoff.events(e)
    assert [x["event"] for x in evs] == ["exported", "settings_saved"]
    assert all(x["id"] and x["at"] for x in evs)


def test_materiality_from_an_entered_benchmark(engagement):
    st = cfg.load_settings(engagement)
    st["materiality"].update(benchmark="total_assets", benchmark_amount=2_000_000_000)
    cfg.save_settings(engagement, st)
    m = materiality(engagement, cfg.load_settings(engagement))
    assert (m["overall"], m["performance"], m["trivial"]) == (20_000_000, 15_000_000, 1_000_000)
    assert m["benchmark_source"] == "entered"


def test_materiality_settings_are_validated(engagement):
    st = cfg.load_settings(engagement)
    st["materiality"]["overall_pct"] = 25
    with pytest.raises(ValueError, match="between"):
        cfg.save_settings(engagement, st)
    st = cfg.load_settings(engagement)
    st["materiality"]["benchmark"] = "pbt"
    with pytest.raises(ValueError, match="benchmark amount"):
        cfg.save_settings(engagement, st)


def test_every_group_has_criteria():
    from lekha.checks import load_catalog

    codes = {s.raw.get("group_code") or s.ref.split("-")[0] for s in load_catalog().values()}
    assert not codes - set(CRITERIA)
