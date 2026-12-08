"""Rendered client files: aliases, formats, determinism and a lossless round trip."""
import hashlib
import json
import re

import numpy as np
import pandas as pd
import pytest

from lekha_synth import Config, generate, spec
from lekha_synth.render import indian, make_profile

from readback import read_back


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("synth")
    generate(Config(n_loans=1000, seed=5), d)
    return d


def test_indian_grouping():
    assert indian(1234567.5) == "12,34,567.50"
    assert indian(999.0) == "999.00"
    assert indian(-100000) == "-1,00,000.00"


def test_headers_come_from_a25_aliases():
    prof = make_profile(5, "client_a")
    aliases = {(c["report"], c["column"]): {a.lower() for a in c["aliases"]} | {c["column"].lower()}
               for c in spec.columns()}
    norm = lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower().replace("%", " pct").replace("#", " no")).strip("_")  # noqa: E731
    for rep, p in prof.items():
        for std, h in p["headers"].items():
            options = {norm(a) for a in aliases[(rep, std)]}
            assert norm(h) in options, (rep, std, h)
        assert len(set(p["headers"].values())) == len(p["headers"]), rep


def test_profiles_differ():
    a, b = make_profile(5, "client_a"), make_profile(5, "client_b")
    diff = sum(a[r]["headers"] != b[r]["headers"] for r in a)
    assert diff > 20


def test_outputs(out):
    man = json.loads((out / "manifest.json").read_text())
    fmts = {f["format"] for f in man["client_files"]}
    assert {"csv", "xlsx"} <= fmts
    reps = {f["report"] for f in man["client_files"]}
    assert reps == set(spec.report_names())
    assert (out / "truth" / "anomalies.csv").exists()
    assert (out / "truth" / "header_map.csv").exists()
    for f in man["client_files"]:
        assert hashlib.sha256((out / "client_files" / f["file"]).read_bytes()).hexdigest() == f["sha256"]


def test_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    ma = generate(Config(n_loans=1000, seed=9), a)
    mb = generate(Config(n_loans=1000, seed=9), b)
    # xlsx files carry a save timestamp, so compare their contents instead of bytes
    for fa, fb in zip(ma["client_files"], mb["client_files"]):
        assert fa["file"] == fb["file"]
        if fa["format"] == "xlsx":
            assert pd.read_excel(a / "client_files" / fa["file"]).equals(pd.read_excel(b / "client_files" / fb["file"]))
        else:
            assert fa["sha256"] == fb["sha256"], fa["file"]


def _std(out):
    std = {}
    for rep in spec.report_names():
        from lekha_synth.render import slug
        p = out / "truth" / "standard" / (slug(rep) + ".parquet")
        std[rep] = pd.read_parquet(p) if p.exists() else pd.read_csv(p.with_suffix(".csv"))
    return std


def test_round_trip_is_lossless(out):
    back = read_back(out)
    std = _std(out)
    types = {(c["report"], c["column"]): c["type"] for c in spec.columns()}
    for rep in spec.report_names():
        a, b = std[rep].reset_index(drop=True), back[rep].reset_index(drop=True)
        assert len(a) == len(b), rep
        if not len(a):
            continue
        keys = list(a.columns)
        for col in keys:
            t = types[(rep, col)]
            x, y = a[col], b[col]
            if t in ("Amount", "Rate"):
                assert np.allclose(x.astype(float).fillna(-9e9), y.astype(float).fillna(-9e9), atol=0.006), (rep, col)
            elif t == "Date":
                assert (pd.to_datetime(x).fillna(pd.Timestamp(0)) == pd.to_datetime(y).fillna(pd.Timestamp(0))).all(), (rep, col)
            elif t in ("Integer", "Flag"):
                assert (x.astype(object).where(x.notna(), None).tolist() == y.astype(object).where(y.notna(), None).tolist()), (rep, col)
            else:
                assert x.where(x.notna(), None).tolist() == y.where(y.notna(), None).tolist(), (rep, col)
