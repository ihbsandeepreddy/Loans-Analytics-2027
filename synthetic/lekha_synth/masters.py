"""Reference data: products, branches, dealers, employees, related parties."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from . import names
from .calendar_util import holidays

# code: (name, roi range, tenure range, amount range, max_ltv, fee %, secured, launch,
#        bureau cutoff, max foir, rate type, dealer-sourced, mix weight, monthly miss prob)
PRODUCTS = {
    "TW": ("Two Wheeler Loan", (11.0, 22.0), (12, 36), (40_000, 150_000), 95.0, 2.0, "HYPOTHECATION",
           date(2015, 4, 1), 650, 60.0, "FIXED", True, 0.33, 0.045),
    "CV": ("Commercial Vehicle Loan", (12.0, 18.0), (24, 60), (500_000, 3_000_000), 90.0, 1.5, "HYPOTHECATION",
           date(2016, 4, 1), 680, 60.0, "FIXED", True, 0.10, 0.035),
    "PL": ("Personal Loan", (13.0, 26.0), (12, 60), (50_000, 1_000_000), None, 2.5, "UNSECURED",
           date(2018, 4, 1), 700, 55.0, "FIXED", False, 0.20, 0.035),
    "HL": ("Home Loan", (8.5, 11.5), (120, 240), (1_000_000, 10_000_000), 80.0, 0.5, "MORTGAGE",
           date(2017, 4, 1), 700, 55.0, "FLOATING", False, 0.08, 0.010),
    "LAP": ("Loan Against Property", (9.5, 14.0), (60, 180), (1_000_000, 20_000_000), 60.0, 1.0, "MORTGAGE",
            date(2017, 4, 1), 680, 60.0, "FLOATING", False, 0.07, 0.015),
    "MFI": ("Microfinance JLG Loan", (20.0, 24.0), (12, 24), (20_000, 80_000), None, 1.0, "UNSECURED",
            date(2019, 4, 1), 0, 50.0, "FIXED", False, 0.22, 0.025),
}
PURPOSE = {"TW": "VEHICLE", "CV": "COMMERCIAL_VEHICLE", "PL": "PERSONAL", "HL": "HOUSE_PURCHASE",
           "LAP": "BUSINESS", "MFI": "INCOME_GENERATION"}
# ECL parameters (percent): PD by stage, LGD by product
PD = {"TW": (2.0, 18.0, 100.0), "CV": (1.8, 16.0, 100.0), "PL": (2.5, 22.0, 100.0),
      "HL": (0.6, 8.0, 100.0), "LAP": (0.9, 10.0, 100.0), "MFI": (2.2, 25.0, 100.0)}
LGD = {"TW": 55.0, "CV": 45.0, "PL": 70.0, "HL": 20.0, "LAP": 30.0, "MFI": 75.0}
AUTHORITY = [("L1", 500_000), ("L2", 2_500_000), ("L3", 10_000_000), ("L4", 50_000_000)]
BOUNCE_CHARGE = 500.0
BENCHMARK_PCT = 6.50  # repo-linked benchmark held flat across the window


def product_master() -> pd.DataFrame:
    rows = []
    for code, p in PRODUCTS.items():
        rows.append({
            "product_code": code, "min_roi_pct": p[1][0], "max_roi_pct": p[1][1],
            "min_tenure_months": p[2][0], "max_tenure_months": p[2][1],
            "max_ltv_pct": p[4] if p[4] is not None else 0.0, "processing_fee_pct": p[5],
            "scheme_code": f"{code}01", "product_launch_date": p[7], "min_age_years": 18,
            "max_age_at_maturity_years": 70 if code in ("HL", "LAP") else 65,
            "bureau_cutoff_score": p[8], "max_foir_pct": p[9], "max_first_emi_gap_days": 50,
        })
    return pd.DataFrame(rows)


def ecl_model() -> pd.DataFrame:
    rows = []
    for code in PRODUCTS:
        for s in (1, 2, 3):
            pd_ = PD[code][s - 1]
            for scen, w, mult in (("BASE", 60.0, 1.0), ("UPSIDE", 15.0, 0.85), ("DOWNSIDE", 25.0, 1.3)):
                rows.append({"stage": f"STAGE{s}", "product_code": code, "scenario_name": scen,
                             "scenario_weight_pct": w, "pd_pct": round(min(pd_ * mult, 100.0), 4),
                             "lgd_pct": LGD[code], "ecl_pct": None})
    df = pd.DataFrame(rows)
    # ECL rate the client uses = weighted PD x LGD
    w = df.assign(x=df.pd_pct * df.scenario_weight_pct / 100).groupby(["stage", "product_code"]).x.sum()
    df["ecl_pct"] = [round(w[(s, p)] * LGD[p] / 100, 4) for s, p in zip(df.stage, df.product_code)]
    return df


def weighted_pd(code: str, stage: int) -> float:
    base = PD[code][stage - 1]
    return min(base * 1.0, 100) * 0.60 + min(base * 0.85, 100) * 0.15 + min(base * 1.3, 100) * 0.25


def authority_matrix() -> pd.DataFrame:
    return pd.DataFrame([{"approval_level": lvl, "max_sanction_amount": float(lim), "product_code": None}
                         for lvl, lim in AUTHORITY])


def approval_level_for(amount: float) -> str:
    for lvl, lim in AUTHORITY:
        if amount <= lim:
            return lvl
    return AUTHORITY[-1][0]


def holiday_calendar() -> pd.DataFrame:
    return pd.DataFrame([{"holiday_date": d, "holiday_name": n, "state": s} for d, n, s in holidays()])


def _pin(rng, prefix):
    return f"{prefix}{rng.integers(1, 99):03d}"


def branches(rng, n) -> pd.DataFrame:
    rows = []
    for i in range(n):
        st, city, pre = names.PLACES[i % len(names.PLACES)]
        rows.append({"branch_code": f"BR{i + 1:03d}", "branch_name": f"{city} {i // len(names.PLACES) + 1}",
                     "state": st, "city": city, "branch_pin_code": _pin(rng, pre), "pin_prefix": pre})
    return pd.DataFrame(rows)


def dealers(rng, n, br: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(n):
        b = br.iloc[i % len(br)]
        kind = "CV" if i % 5 == 0 else "TW"
        price = float(rng.integers(60, 180) * 1000) if kind == "TW" else float(rng.integers(8, 35) * 100_000)
        rows.append({"dealer_code": f"DL{i + 1:04d}",
                     "dealer_name": f"{b.city} {names.DEALER_WORDS[i % len(names.DEALER_WORDS)]} {i + 1}",
                     "branch_code": b.branch_code, "dealer_kind": kind,
                     "dealer_account_no": f"{rng.integers(10**11, 10**12 - 1)}", "asset_cost": price})
    return pd.DataFrame(rows)


def _person(rng):
    return f"{rng.choice(names.STAFF_FIRST_NAMES)} {rng.choice(names.LAST_NAMES)}"


def employees(rng, n, br: pd.DataFrame, start: date) -> pd.DataFrame:
    """HR master. Roles: OPS (maker), CHK (checker), APR (approver L1-L4), AGT (field agent)."""
    rows = []
    roles = (["OPS"] * 40 + ["CHK"] * 25 + ["APR"] * 25 + ["AGT"] * 30)[:n]
    for i, role in enumerate(roles):
        b = br.iloc[i % len(br)]
        level = None
        if role == "APR":
            level = ["L1", "L1", "L1", "L2", "L2", "L3", "L4"][i % 7]
        rows.append({"maker_id": f"EMP{i + 1:05d}", "party_name": _person(rng), "role": role,
                     "approval_level": level, "branch_code": b.branch_code,
                     "mobile_no": f"9{rng.integers(10**8, 10**9 - 1)}",
                     "address": f"Staff Qtrs {i + 1}, {rng.choice(names.STREETS)}, {b.city}",
                     "bank_account_no": f"{rng.integers(10**13, 10**14 - 1)}",
                     "pan": None, "exit_date": None, "user_status": "ACTIVE",
                     "join_date": start - timedelta(days=int(rng.integers(400, 3000)))})
    df = pd.DataFrame(rows)
    return df


def related_parties(rng) -> pd.DataFrame:
    rels = ["Director", "Director", "Director", "Independent Director", "KMP - CFO", "KMP - CS",
            "Relative of Director", "Relative of Director", "Promoter Group Entity", "KMP - CEO"]
    rows = [{"pan": None, "party_name": _person(rng), "relationship": r} for r in rels]
    return pd.DataFrame(rows)
