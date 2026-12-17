"""Engagement settings: analytic parameters, output choices and the review period.

Stored in ``<engagement>/settings.yaml`` (a configuration file, rewritten on save; the data
layers stay immutable). Everything has a default, so an engagement with no file runs as
before.

* ``params`` - values for the analytics' parameters, by parameter name (``tolerance_abs``,
  ``cash_limit_inr`` ...). A name is shared by every analytic that uses it; a value set
  here replaces the catalog default for all of them. :func:`parameter_catalog` lists every
  parameter the catalog knows, grouped for the settings screen.
* ``outputs`` - how many high-risk customers to profile, the TOC/TOD sample size, whether
  outputs show customer names, and how many rows an Excel sheet holds before the full list
  goes to CSV only.
* ``scoring`` - the points each exception severity adds to a LAN's / customer's risk score.
* ``periods`` - how the tapes are grouped into review periods (see :func:`periods`).
* ``materiality`` - the SA 320 benchmark and percentages: overall materiality is
  ``overall_pct`` of the benchmark (gross loans from the EAD unless an amount is entered),
  performance materiality ``performance_pct`` of it, clearly trivial ``trivial_pct`` of it.
  Used by the draft observations and the workbook (see
  :mod:`lekha.reporting.observations`).
* ``iracp`` - RBI IRACP provisioning rates (%) used by the IRACP vs Ind AS 109 schedule
  (see :mod:`lekha.reporting.schedules`).
* ``team`` - the engagement team shown on the working papers and offered on sign-offs.
"""

from __future__ import annotations

import copy
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from lekha.storage import Engagement

_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

DEFAULTS: dict[str, Any] = {
    # The review period: blank start = first tape; blank end (the cut-off) = latest tape.
    "review": {"period_start": None, "period_end": None},
    "params": {},
    "outputs": {
        "risk_customers": 50,
        "sample_size": 300,
        "show_customer_names": True,
        "excel_rows_per_sheet": 100_000,
    },
    "scoring": {
        "severity_points": {"High": 10, "Medium": 5, "Low": 2},
        "amount_points_per_lakh": 1.0,
        "amount_points_cap": 20,
        "analytic_points": 3,
        "npa_points": 8,
        "dpd_points_per_30": 2,
    },
    "materiality": {
        "benchmark": "gross_loans",  # gross_loans | total_assets | pbt | revenue | custom
        "benchmark_amount": None,  # blank with gross_loans = EAD principal at the cut-off
        "overall_pct": 1.0,
        "performance_pct": 75.0,
        "trivial_pct": 5.0,
        "rationale": "",
    },
    "team": {"firm": "", "frn": "", "partner": "", "preparer": "", "reviewer": ""},
    # RBI IRACP provisioning rates (%) for the IRACP vs Ind AS 109 schedule.
    "iracp": {
        "standard_pct": 0.40,
        "substandard_pct": 10.0,
        "d1_secured_pct": 20.0,
        "d2_secured_pct": 30.0,
        "d3_secured_pct": 50.0,
        "doubtful_unsecured_pct": 100.0,
        "loss_pct": 100.0,
    },
    "periods": {
        "mode": "tape",  # tape | month | quarter | half_year | year | custom
        "custom": [],  # [{"name": "Q1", "start": "2026-04-01", "end": "2026-06-30"}]
        "compare": "previous",  # previous | first
    },
}

#: Sections of the settings screen, in order, and the parameters (by name or unit) in each.
SECTIONS: tuple[tuple[str, str], ...] = (
    ("materiality", "Materiality and tolerances"),
    ("limits", "Authorisation, cash and regulatory limits"),
    ("tenure", "Tenure, age and dates"),
    ("ageing", "Ageing, DPD and staging"),
    ("thresholds", "Detection thresholds"),
    ("policy", "Credit policy tables"),
    ("other", "Other"),
)

_SECTION_OF = {
    "materiality": ("tolerance", "apr_tolerance", "roi_tolerance", "materiality"),
    "limits": ("limit", "cap_", "_cap", "authority", "crilc", "threshold_inr", "income_limit"),
    "tenure": ("tenure", "age", "date", "days", "months", "years", "holding", "probation"),
    "ageing": ("ageing", "dpd", "stage", "sma", "bucket", "npa", "mob"),
    "thresholds": (
        "pct",
        "threshold",
        "sd_",
        "top_",
        "jaro",
        "similarity",
        "psi",
        "shock",
        "drop",
        "burst",
        "cluster",
        "swing",
    ),
    "policy": ("rates", "cutoffs", "pattern", "hours", "order", "fields", "basis", "table"),
}

_UNIT_LABEL = {
    "INR": "₹",
    "pct": "%",
    "pct points": "% points",
    "days": "days",
    "months": "months",
    "years": "years",
    "count": "count",
}


def settings_path(e: Engagement) -> Path:
    return e.root / "settings.yaml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "params":
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_settings(e: Engagement) -> dict[str, Any]:
    p = settings_path(e)
    doc = yaml.load(p.read_text(encoding="utf-8"), Loader=_YAML_LOADER) if p.exists() else {}
    return _merge(DEFAULTS, doc or {})


def save_settings(e: Engagement, doc: dict[str, Any]) -> dict[str, Any]:
    """Validate, merge over the defaults and write; returns the stored settings."""
    s = _merge(DEFAULTS, doc or {})
    o = s["outputs"]
    for k, lo, hi in (
        ("risk_customers", 1, 10_000),
        ("sample_size", 1, 100_000),
        ("excel_rows_per_sheet", 1_000, 1_000_000),
    ):
        try:
            o[k] = max(lo, min(hi, int(o[k])))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{k} must be a whole number") from exc
    o["show_customer_names"] = bool(o.get("show_customer_names"))
    if s["periods"].get("mode") not in ("tape", "month", "quarter", "half_year", "year", "custom"):
        raise ValueError("period mode must be tape, month, quarter, half_year, year or custom")
    for p in s["periods"].get("custom") or []:
        try:
            if date.fromisoformat(str(p["start"])) > date.fromisoformat(str(p["end"])):
                raise ValueError(f"period {p.get('name')!r} ends before it starts")
        except (KeyError, TypeError) as exc:
            raise ValueError("each custom period needs a name, start and end") from exc
    for k in ("period_start", "period_end"):
        v = s["review"].get(k)
        if v in ("", None):
            s["review"][k] = None
        else:
            try:
                s["review"][k] = date.fromisoformat(str(v)).isoformat()
            except ValueError as exc:
                raise ValueError(f"{k.replace('_', ' ')} must be a date (YYYY-MM-DD)") from exc
    m = s["materiality"]
    if m.get("benchmark") not in ("gross_loans", "total_assets", "pbt", "revenue", "custom"):
        raise ValueError(
            "materiality benchmark must be gross_loans, total_assets, pbt, revenue or custom"
        )
    for k, lo, hi in (
        ("overall_pct", 0.01, 10),
        ("performance_pct", 10, 100),
        ("trivial_pct", 0, 50),
    ):
        try:
            v = float(m.get(k))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"materiality {k.replace('_', ' ')} must be a number") from exc
        if not lo <= v <= hi:
            raise ValueError(f"materiality {k.replace('_pct', '')} % must be between {lo} and {hi}")
        m[k] = v
    if m.get("benchmark_amount") in ("", None):
        m["benchmark_amount"] = None
        if m["benchmark"] != "gross_loans":
            raise ValueError("enter the benchmark amount for that materiality benchmark")
    else:
        try:
            m["benchmark_amount"] = float(m["benchmark_amount"])
        except (TypeError, ValueError) as exc:
            raise ValueError("the materiality benchmark amount must be a number") from exc
        if m["benchmark_amount"] <= 0:
            raise ValueError("the materiality benchmark amount must be above zero")
    s["team"] = {k: str(v or "").strip() for k, v in (s.get("team") or {}).items()}
    for k, v in (s.get("iracp") or {}).items():
        try:
            s["iracp"][k] = float(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"IRACP rate {k.replace('_', ' ')} must be a number") from exc
        if not 0 <= s["iracp"][k] <= 100:
            raise ValueError(f"IRACP rate {k.replace('_', ' ')} must be between 0 and 100")
    r = s["review"]
    if r["period_start"] and r["period_end"] and r["period_start"] > r["period_end"]:
        raise ValueError("the review period ends before it starts")
    s["params"] = {k: v for k, v in (s.get("params") or {}).items() if v not in ("", None)}
    settings_path(e).write_text(
        yaml.safe_dump(s, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return s


def _section(name: str, unit: str | None) -> str:
    if unit in ("table", "list", "regex", "time range", "column", "date list"):
        return "policy"
    for sec, keys in _SECTION_OF.items():
        if any(k in name for k in keys):
            return sec
    return "other"


def _label(name: str) -> str:
    words = name.replace("_inr", "").replace("_pct", "").replace("_", " ").strip()
    fixes = {
        "dpd": "DPD",
        "npa": "NPA",
        "roi": "ROI",
        "apr": "APR",
        "ltv": "LTV",
        "emi": "EMI",
        "emis": "EMIs",
        "kyc": "KYC",
        "psi": "PSI",
        "pd": "PD",
        "lgd": "LGD",
        "ccf": "CCF",
        "mrr": "MRR",
        "dlg": "DLG",
        "crilc": "CRILC",
        "sma": "SMA",
        "mob": "MOB",
        "alm": "ALM",
        "abs": "(absolute)",
        "sd": "SD",
        "lan": "LAN",
    }
    out = " ".join(fixes.get(w, w) for w in words.split())
    return out[:1].upper() + out[1:]


def parameter_catalog(catalog: dict) -> list[dict[str, Any]]:
    """Every parameter of the analytics in ``catalog`` (``{ref: CheckSpec}``): name, label,
    unit, default, where the value should come from, the analytics using it and its section.
    """
    by_name: dict[str, dict[str, Any]] = {}
    for ref, spec in catalog.items():
        for name, meta in (spec.params or {}).items():
            meta = meta or {}
            p = by_name.setdefault(
                name,
                {
                    "name": name,
                    "label": _label(name),
                    "unit": meta.get("unit"),
                    "unit_label": _UNIT_LABEL.get(meta.get("unit"), meta.get("unit") or ""),
                    "default": meta.get("default"),
                    "source": meta.get("source"),
                    "used_by": [],
                    "section": _section(name, meta.get("unit")),
                },
            )
            if p["default"] is None and meta.get("default") is not None:
                p["default"] = meta.get("default")
            p["used_by"].append({"ref": ref, "title": spec.title})
    order = {k: i for i, (k, _) in enumerate(SECTIONS)}
    return sorted(by_name.values(), key=lambda p: (order[p["section"]], p["label"]))


def check_params(e: Engagement, catalog: dict) -> dict[str, dict[str, Any]]:
    """Per-analytic overrides for :func:`lekha.checks.run_checks` from the saved settings."""
    values = load_settings(e)["params"]
    out: dict[str, dict[str, Any]] = {}
    for ref, spec in catalog.items():
        mine = {k: values[k] for k in (spec.params or {}) if k in values}
        if mine:
            out[ref] = mine
    return out


# --- review periods --------------------------------------------------------------------


def _period_of(t: date, mode: str) -> tuple[str, date, date]:
    from calendar import monthrange

    if mode == "month":
        s = t.replace(day=1)
        return t.strftime("%b-%Y"), s, t.replace(day=monthrange(t.year, t.month)[1])
    # Indian financial year: April to March.
    fy = t.year if t.month >= 4 else t.year - 1
    fy_label = f"FY{str(fy + 1)[-2:]}"
    if mode == "quarter":
        q = ((t.month - 4) % 12) // 3  # 0 = Apr-Jun
        sm = 4 + 3 * q
        sy = fy if sm <= 12 else fy + 1
        sm = sm if sm <= 12 else sm - 12
        em = sm + 2
        s = date(sy, sm, 1)
        return f"Q{q + 1} {fy_label}", s, date(sy, em, monthrange(sy, em)[1])
    if mode == "half_year":
        h = 0 if t.month in (4, 5, 6, 7, 8, 9) else 1
        s = date(fy, 4, 1) if h == 0 else date(fy, 10, 1)
        en = date(fy, 9, 30) if h == 0 else date(fy + 1, 3, 31)
        return f"H{h + 1} {fy_label}", s, en
    return fy_label, date(fy, 4, 1), date(fy + 1, 3, 31)


def periods(e: Engagement | None, tapes: list[date], doc: dict | None = None) -> list[dict]:
    """The review periods: ``[{name, start, end, tapes, closing_tape}]`` in date order.

    ``tape`` (the default) makes each tape its own period. ``month`` / ``quarter`` /
    ``half_year`` / ``year`` group tapes into calendar months or Indian financial-year
    periods (April to March); ``custom`` uses the periods the auditor typed. A period's
    *closing tape* is its latest tape: period-on-period analytics compare closing tapes.
    """
    s = doc or (load_settings(e) if e else DEFAULTS)
    mode = s["periods"].get("mode", "tape")
    tapes = sorted(set(tapes))
    out: list[dict] = []
    if mode == "custom" and s["periods"].get("custom"):
        for p in s["periods"]["custom"]:
            st, en = date.fromisoformat(str(p["start"])), date.fromisoformat(str(p["end"]))
            mine = [t for t in tapes if st <= t <= en]
            out.append({"name": p["name"], "start": st, "end": en, "tapes": mine})
        out.sort(key=lambda p: p["start"])
    elif mode == "tape" or mode == "custom":
        for t in tapes:
            out.append({"name": t.strftime("%d-%b-%Y"), "start": t, "end": t, "tapes": [t]})
    else:
        groups: dict[str, dict] = {}
        for t in tapes:
            name, st, en = _period_of(t, mode)
            g = groups.setdefault(name, {"name": name, "start": st, "end": en, "tapes": []})
            g["tapes"].append(t)
        out = sorted(groups.values(), key=lambda p: p["start"])
    for p in out:
        p["closing_tape"] = max(p["tapes"]) if p["tapes"] else None
    return out
