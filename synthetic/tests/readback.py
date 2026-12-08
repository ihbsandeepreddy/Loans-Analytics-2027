"""Reference reader for the rendered client files (test helper).

It undoes exactly what render.py did, using the truth files, so a test can
prove the client files carry the same data as the standard tables.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from lekha_synth import spec


def parse_amount(v):
    if v is None or (isinstance(v, float) and np.isnan(v)) or v == "":
        return np.nan
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if s.endswith(" Cr"):
        neg, s = True, s[:-3]
    elif s.endswith(" Dr"):
        s = s[:-3]
    s = s.replace(",", "").replace("₹", "")
    x = float(s)
    return -x if neg else x


def read_back(out_dir: Path) -> dict[str, pd.DataFrame]:
    out_dir = Path(out_dir)
    man = json.loads((out_dir / "manifest.json").read_text())
    prof = json.loads((out_dir / "truth" / "render_profile.json").read_text())
    hm = pd.read_csv(out_dir / "truth" / "header_map.csv", dtype=str)
    frames: dict[str, list] = {}
    for f in man["client_files"]:
        rep, path = f["report"], out_dir / "client_files" / f["file"]
        if f["format"] == "xlsx":
            df = pd.read_excel(path, dtype=object)
        else:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, sep="|" if f["format"] == "txt" else ",")
        frames.setdefault(rep, []).append(df)
    out = {}
    for rep, parts in frames.items():
        df = pd.concat(parts, ignore_index=True)
        m = hm[hm.report == rep].set_index("client_header").standard_column.to_dict()
        df = df.rename(columns=m)
        p = prof[rep]
        t, fl = p["flag_style"]
        for c in spec.report_columns(rep):
            col, typ = c["column"], c["type"]
            s = df[col].replace("", np.nan)
            if typ == "Date":
                if p["format"] == "xlsx":
                    df[col] = pd.to_datetime(s)
                else:
                    df[col] = pd.to_datetime(s, format=p["date_format"], errors="coerce").fillna(
                        pd.to_datetime(s, format=p["date_format"] + " %H:%M:%S", errors="coerce"))
            elif typ == "Amount":
                df[col] = s.map(parse_amount).astype(float)
            elif typ == "Rate":
                df[col] = s.map(lambda v: np.nan if pd.isna(v) else float(str(v).rstrip("%"))).astype(float)
            elif typ == "Integer":
                df[col] = pd.to_numeric(s).astype("Int64")
            elif typ == "Flag":
                df[col] = s.map(lambda v: pd.NA if pd.isna(v) else str(v) == t).astype("boolean")
            else:
                df[col] = s.map(lambda v: None if pd.isna(v) else re.sub(r"\.0$", "", str(v)) if isinstance(v, float) else str(v))
        out[rep] = df[[c["column"] for c in spec.report_columns(rep)]]
    return out
