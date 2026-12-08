"""Write the standard-named reports out the way a client would send them.

For each A24 report the renderer draws, from a seeded profile:

* a client file name from the A24 "client variants" list;
* a header for every column from its A25 aliases, in one casing style;
* a date format, an amount style (plain, Indian digit grouping, Dr/Cr
  suffixes, brackets for negatives), a flag style and a rate style;
* a file format (CSV, XLSX, or pipe-delimited TXT).

Monthly tape reports (EAD, NPA Report, Interest File, ...) are split into one
file per as-on date, as clients usually send them. Every choice is written to
``truth/render_profile.json`` and every header to ``truth/header_map.csv`` so
the mapper and parsers can be tested against the right answer.
"""
from __future__ import annotations

import json
import re
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

from . import spec

DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%y", "%d-%b-%Y", "%d.%m.%Y"]
AMOUNT_STYLES = ["plain", "indian", "indian", "plain_2dp"]
FLAG_STYLES = [("Y", "N"), ("Yes", "No"), ("1", "0"), ("TRUE", "FALSE")]
CASE_STYLES = ["as_is", "upper", "snake", "title"]
SPLIT_BY_DATE = {"EAD", "NPA Report", "Interest File", "CIC Submission File", "EIR Schedule"}
XLSX_MAX_ROWS = 15_000


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()


def indian(x: float) -> str:
    neg = x < 0
    s = f"{abs(x):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1])
        whole = head + "," + tail
    return ("-" if neg else "") + whole + "." + frac


def _case(h: str, style: str) -> str:
    if style == "upper":
        return h.upper()
    if style == "snake":
        h = h.replace("%", " pct").replace("#", " no")
        return re.sub(r"[^A-Za-z0-9]+", "_", h).strip("_").lower()
    if style == "title":
        return " ".join(w[:1].upper() + w[1:] for w in h.split(" "))
    return h


def make_profile(seed: int, profile: str) -> dict:
    rng = np.random.default_rng(zlib.crc32(f"{seed}:{profile}".encode()))
    prof, names_used = {}, set()
    for rep in spec.reports():
        name = rep["report"]
        variants = rep["client_names"] or [name]
        cols = spec.report_columns(name)
        case = str(rng.choice(CASE_STYLES))
        used, headers = set(), {}
        for c in cols:
            options = list(c["aliases"]) + [c["column"]]
            # aliases mostly, the standard name now and then
            p = np.array([0.9 / max(len(options) - 1, 1)] * (len(options) - 1) + [0.1]) if len(options) > 1 else None
            h = None
            for _ in range(10):
                cand = _case(str(rng.choice(options, p=p)), case)
                if cand not in used:
                    h = cand
                    break
            if h is None:
                h = _case(c["column"], case)
            used.add(h)
            headers[c["column"]] = h
        fmt = "csv"
        u = rng.random()
        if u < 0.25:
            fmt = "xlsx"
        elif u < 0.35:
            fmt = "txt"
        cname = str(rng.choice(variants))
        if cname.lower() in names_used:
            cname = name.replace("/", "-")
        names_used.add(cname.lower())
        prof[name] = {
            "client_report_name": cname,
            "format": fmt,
            "date_format": str(rng.choice(DATE_FORMATS)),
            "amount_style": "dr_cr" if name == "GL/TB" else str(rng.choice(AMOUNT_STYLES)),
            "flag_style": list(FLAG_STYLES[int(rng.integers(0, len(FLAG_STYLES)))]),
            "rate_style": "percent_sign" if rng.random() < 0.2 else "number",
            "case_style": case,
            "headers": headers,
        }
    return prof


def _fmt_amount(v, style):
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA:
        return ""
    v = float(v)
    if style == "plain":
        return f"{v:.2f}".rstrip("0").rstrip(".") if v == int(v) else f"{v:.2f}"
    if style == "plain_2dp":
        return f"{v:.2f}"
    if style == "indian":
        return f"({indian(-v)})" if v < 0 else indian(v)
    if style == "dr_cr":
        return f"{indian(abs(v))} {'Dr' if v >= 0 else 'Cr'}"
    return str(v)


def render_frame(rep: str, df: pd.DataFrame, prof: dict, native_excel: bool) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    types = {c["column"]: c["type"] for c in spec.report_columns(rep)}
    t, f = prof["flag_style"]
    for col in df.columns:
        s = df[col]
        typ = types.get(col, "Text")
        h = prof["headers"][col]
        if typ == "Date":
            if native_excel:
                out[h] = s
            else:
                has_time = s.notna().any() and (s.dropna().dt.time != pd.Timestamp(0).time()).any()
                fmt = prof["date_format"] + (" %H:%M:%S" if has_time else "")
                out[h] = s.dt.strftime(fmt).fillna("")
        elif typ == "Amount":
            style = prof["amount_style"]
            if style == "dr_cr" and col != "gl_balance":
                style = "indian"
            out[h] = s if native_excel else [_fmt_amount(v, style) for v in s]
        elif typ == "Rate":
            if prof["rate_style"] == "percent_sign" and not native_excel:
                out[h] = ["" if pd.isna(v) else f"{float(v):.2f}%" for v in s]
            else:
                out[h] = s
        elif typ == "Flag":
            out[h] = ["" if pd.isna(v) else (t if bool(v) else f) for v in s]
        else:
            out[h] = s
    return out


def write_client_files(R: dict[str, pd.DataFrame], out_dir: Path, cfg) -> tuple[list[dict], dict]:
    prof = make_profile(cfg.seed, cfg.profile)
    files_dir = out_dir / "client_files"
    files_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for rep, df in R.items():
        p = prof[rep]
        parts = [(None, df)]
        if rep in SPLIT_BY_DATE and "as_on_date" in df.columns and df.as_on_date.nunique() > 1:
            parts = [(d, g) for d, g in df.groupby("as_on_date")]
        for d, g in parts:
            fmt = p["format"]
            if fmt == "xlsx" and len(g) > XLSX_MAX_ROWS:
                fmt = "csv"
            base = p["client_report_name"].replace("/", "-")
            name = f"{base}_{pd.Timestamp(d):%Y%m%d}" if d is not None else base
            native = fmt == "xlsx"
            frame = render_frame(rep, g.reset_index(drop=True), p, native)
            path = files_dir / f"{name}.{fmt}"
            if fmt == "csv":
                frame.to_csv(path, index=False)
            elif fmt == "txt":
                frame.to_csv(path, index=False, sep="|")
            else:
                with pd.ExcelWriter(path, engine="openpyxl") as xw:
                    frame.to_excel(xw, index=False, sheet_name=base[:31])
            written.append({"file": path.name, "report": rep, "as_on_date": None if d is None else str(pd.Timestamp(d).date()),
                            "format": fmt, "rows": len(g)})
    return written, prof


def header_map(prof: dict) -> pd.DataFrame:
    rows = []
    for rep, p in prof.items():
        for std, h in p["headers"].items():
            rows.append({"report": rep, "client_report_name": p["client_report_name"], "client_header": h,
                         "standard_column": std})
    return pd.DataFrame(rows)


def save_profile(prof: dict, path: Path):
    path.write_text(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "headers"} for k, v in prof.items()},
                               indent=1))
