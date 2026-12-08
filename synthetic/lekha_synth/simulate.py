"""Simulate a loan book through its whole life.

The output is the *truth*: standard-named tables that are internally
consistent, so every A20/A21 check should return no exceptions on them
(see docs/CONVENTIONS.md for the accounting conventions used). Anomalies are
planted afterwards by ``anomalies.py``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

from . import masters as M
from . import names
from .calendar_util import (add_months, is_business_day, month_end, month_ends,
                            next_business_day)
from .config import Config
from .finance import schedule
from .identity import IdentityFactory


@dataclass
class World:
    cfg: Config
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)

    def __getitem__(self, k):
        return self.tables[k]


# ----------------------------------------------------------------------------
# helpers


def _r2(x):
    return float(round(x + 0.0, 2))


def _rand_date(rng, a: date, b: date) -> date:
    return a + timedelta(days=int(rng.integers(0, max((b - a).days, 0) + 1)))


def _rand_ts(rng, d: date, h0=9, h1=19) -> datetime:
    return datetime.combine(d, time(int(rng.integers(h0, h1)), int(rng.integers(0, 60)), int(rng.integers(0, 60))))


# ----------------------------------------------------------------------------
# customers and loans


def _build_loans(cfg: Config, rng, ids: IdentityFactory, br, dl, hr):
    codes = list(M.PRODUCTS)
    weights = np.array([M.PRODUCTS[c][12] for c in codes])
    prod = rng.choice(codes, size=cfg.n_loans, p=weights / weights.sum())

    # Disbursement dates with a growing book: density rises linearly over time.
    span = (cfg.period_end - cfg.book_start).days
    u = np.sqrt(rng.random(cfg.n_loans))
    disb_days = (u * span).astype(int)

    approvers = hr[hr.role == "APR"]
    makers = hr[hr.role == "OPS"].maker_id.tolist()
    checkers = hr[hr.role == "CHK"].maker_id.tolist()
    seq: dict[str, int] = {}
    loans, custs = [], []
    order = np.argsort(disb_days, kind="stable")
    for idx in order:
        code = prod[idx]
        p = M.PRODUCTS[code]
        disb = next_business_day(cfg.book_start + timedelta(days=int(disb_days[idx])))
        while disb == month_end(disb) or not is_business_day(disb):  # no month-end-day disbursals
            disb -= timedelta(days=1)
        if disb > cfg.period_end:
            disb = cfg.period_end
            while not is_business_day(disb):
                disb -= timedelta(days=1)
        if code in ("TW", "CV"):
            dsub = dl[dl.dealer_kind == code]
            d = dsub.iloc[int(rng.integers(0, len(dsub)))]
            branch = br[br.branch_code == d.branch_code].iloc[0]
            dealer_code = d.dealer_code
        else:
            branch = br.iloc[int(rng.integers(0, len(br)))]
            d = None
            dealer_code = "DIRECT"

        # customer
        name = ids.person()
        cust_id = f"CUS{len(custs) + 1:07d}"
        age = int(rng.integers(23, 50))
        tenure_rng = p[2]
        step = 12 if tenure_rng[1] >= 60 else 6
        tenure = int(rng.choice(np.arange(tenure_rng[0], tenure_rng[1] + 1, step)))
        bureau = int(rng.integers(max(p[8], 600) + 10, 860)) if p[8] else int(rng.integers(0, 2)) * int(rng.integers(650, 800))
        rate_lo, rate_hi = p[1]
        score_adj = (860 - max(bureau, 600)) / 260 if bureau else 0.6
        roi = round((rate_lo + (rate_hi - rate_lo) * (0.25 * rng.random() + 0.75 * score_adj)) * 20) / 20
        roi = float(min(max(roi, rate_lo), rate_hi))

        asset_cost = None
        if code in ("TW", "CV"):
            asset_cost = float(round(d.asset_cost * rng.uniform(0.80, 1.0), -2))
            ltv = rng.uniform(0.70, 0.90 if code == "TW" else 0.85)
            amount = float(round(asset_cost * ltv, -3))
        elif code in ("HL", "LAP"):
            amount = float(round(rng.uniform(*p[3]), -4))
            asset_cost = float(round(amount / rng.uniform(0.40, p[4] / 100 - 0.02), -4))
        else:
            amount = float(round(rng.uniform(*p[3]), -3))
        amount = float(min(max(amount, p[3][0]), p[3][1]))
        if asset_cost is not None and p[4] is not None:
            amount = float(min(amount, np.floor(asset_cost * (p[4] - 1) / 100 / 1000) * 1000))

        # dates
        sanction = disb - timedelta(days=int(rng.integers(0, 11)))
        application = sanction - timedelta(days=int(rng.integers(0, 8)))
        due_day = int(rng.choice([5, 10, 15]))
        first_due = add_months(disb, 1, due_day)
        if (first_due - disb).days < 20:
            first_due = add_months(first_due, 1, due_day)
        dues, prin, intr, inst, emi = schedule(amount, roi, tenure, first_due)
        maturity = dues[-1]
        dob = date(disb.year - age, int(rng.integers(1, 13)), int(rng.integers(1, 29)))
        max_age = 70 if code in ("HL", "LAP") else 65
        if (maturity - dob).days / 365.25 >= max_age - 1:
            dob = date(maturity.year - max_age + 3, dob.month, dob.day)

        fee = _r2(amount * p[5] / 100)
        insurance = _r2(amount * rng.uniform(0.01, 0.02)) if code in ("TW", "CV", "PL") else 0.0
        other = 500.0 if code != "MFI" else 0.0
        subv_pct = float(rng.choice([1.0, 2.0, 3.0])) if code == "TW" and rng.random() < 0.3 else 0.0
        subv = _r2(amount * subv_pct / 100)
        dsa = _r2(amount * 0.01) if (code in ("TW", "CV") or (code == "PL" and rng.random() < 0.5)) else 0.0
        net = _r2(amount - fee - insurance - other - subv)
        foir_target = rng.uniform(20, p[9] - 3)
        income = float(round(emi / (foir_target / 100), -2))
        foir = round(emi / income * 100, 2)
        level = M.approval_level_for(amount)
        lvl_rank = {"L1": 1, "L2": 2, "L3": 3, "L4": 4}
        ok_apr = approvers[approvers.approval_level.map(lvl_rank) >= lvl_rank[level]]
        approver = ok_apr.maker_id.iloc[int(rng.integers(0, len(ok_apr)))]
        borrower_type = "INDIVIDUAL"
        if code in ("CV", "LAP") and rng.random() < 0.25:
            borrower_type = "PROPRIETORSHIP"
        risk_grade = "A" if bureau >= 780 else "B" if bureau >= 720 else "C" if bureau >= 680 else "D"
        if p[10] == "FLOATING":
            next_reset = add_months(month_end(cfg.period_end) + timedelta(days=1), 2 - (cfg.period_end.month - 1) % 3, 1)
        else:
            next_reset = None

        key = f"{code}{branch.branch_code[2:]}"
        seq[key] = seq.get(key, 0) + 1
        lan = f"{code}{branch.branch_code[2:]}{seq[key]:06d}"
        if code == "MFI":
            lan = f"MF{branch.branch_code[2:]}{seq[key]:07d}"
        if code == "LAP":
            lan = f"LP{branch.branch_code[2:]}{seq[key]:07d}"
        if len(lan) == 11:  # TW/CV/PL/HL -> pad to 12 like the others
            lan = lan[:5] + "0" + lan[5:]

        city = branch.city
        risk_cat = str(rng.choice(["LOW", "MEDIUM", "HIGH"], p=[0.7, 0.25, 0.05]))
        kyc_date = application - timedelta(days=int(rng.integers(0, 30)))
        group_id = f"JLG{branch.branch_code[2:]}{int(rng.integers(1, 80)):03d}" if code == "MFI" else None
        custs.append({
            "customer_id": cust_id, "customer_name": name, "pan": ids.pan("P"), "birth_date": dob,
            "mobile_no": ids.mobile(), "email": ids.email(name), "address": ids.address(city),
            "pin_code": f"{branch.pin_prefix}{int(rng.integers(1, 99)):03d}", "state": branch.state,
            "bank_account_no": ids.account(), "kyc_date": kyc_date, "ckyc_no": ids.ckyc(),
            "risk_category": risk_cat, "last_kyc_update_date": kyc_date,
            "monthly_income": income, "bureau_score": bureau, "father_name": ids.person().split()[0] + " " + name.split()[-1],
            "employer_name": str(rng.choice(names.EMPLOYERS)),
            "guarantor_id": None, "group_id": group_id,
            "household_income": float(round(income * rng.uniform(1.0, 1.6), -2)) if code == "MFI" else None,
            "device_id": ids.device(), "home_branch": branch.branch_code,
        })
        loans.append({
            "lan": lan, "customer_id": cust_id, "product_code": code, "branch_code": branch.branch_code,
            "sanction_date": sanction, "sanction_amount": amount, "disbursement_date": disb,
            "disbursed_amount": amount, "roi_pct": roi, "tenure_months": tenure, "emi_amount": emi,
            "first_emi_date": first_due, "interest_start_date": disb, "maturity_date": maturity,
            "scheme_code": f"{code}01", "application_date": application, "rate_type": p[10],
            "asset_id": ids.chassis() if code in ("TW", "CV") else (f"PROP{len(loans) + 1:08d}" if code in ("HL", "LAP") else None),
            "asset_cost": asset_cost, "processing_fee": fee, "insurance_amount": insurance,
            "other_charges": other, "advance_emi_deducted": 0.0, "subvention_amount": subv,
            "subvention_pct": subv_pct, "net_disbursed_amount": net, "dealer_code": dealer_code,
            "sanction_approver_id": approver, "approval_level": level, "restructure_flag": False,
            "assignment_flag": False, "bureau_score": bureau, "monthly_income": income, "foir_pct": foir,
            "booking_date": disb, "loan_purpose": M.PURPOSE[code], "borrower_type": borrower_type,
            "cancelled_flag": False, "restructure_date": None, "original_roi_pct": roi,
            "original_tenure_months": tenure, "original_emi_amount": emi, "dsa_commission_amount": dsa,
            "invoice_no": f"INV/{disb.year}/{len(loans) + 1:07d}" if code in ("TW", "CV") else None,
            "invoice_date": (disb - timedelta(days=int(rng.integers(0, 4)))) if code in ("TW", "CV") else None,
            "security_type": p[6], "deviation_flag": bool(rng.random() < 0.05), "risk_grade": risk_grade,
            "next_reset_date": next_reset, "due_day": due_day,
            "maker_id": str(rng.choice(makers)), "checker_id": str(rng.choice(checkers)),
            "_sched": (dues, prin, intr, inst),
        })
    return pd.DataFrame(loans), pd.DataFrame(custs)


# ----------------------------------------------------------------------------
# behaviour


def _simulate_behaviour(loan, rng, horizon: date, agents: list[str]):
    """Return (pay_dates, receipts, bounces, terminal) for one loan."""
    code = loan["product_code"]
    dues, prin, intr, inst = loan["_sched"]
    n = len(dues)
    pmiss = M.PRODUCTS[code][13] * (1.6 if loan["bureau_score"] and loan["bureau_score"] < 700 else 1.0)
    pay = [None] * n
    charges = 0.0
    bounces_pending = 0
    receipts, bounces = [], []
    terminal = None
    nach = code != "MFI"
    principal_paid = 0.0

    def receipt(d, idxs, kind="EMI", mode=None, extra_principal=0.0, extra_interest=0.0, fc_charge=0.0,
                amount_override=None):
        nonlocal charges, bounces_pending, principal_paid
        p_amt = float(sum(prin[j] for j in idxs)) + extra_principal
        i_amt = float(sum(intr[j] for j in idxs)) + extra_interest
        c_amt = charges + fc_charge
        if amount_override is not None:  # allocate charges -> interest -> principal
            left = amount_override
            c_amt = min(c_amt, left); left -= c_amt
            i_amt = min(i_amt, left); left -= i_amt
            p_amt = left
        if mode is None:
            if code == "MFI":
                mode = "CASH"
            elif kind == "EMI" and idxs and d == next_business_day(dues[idxs[-1]]) and len(idxs) == 1:
                mode = "NACH"
            else:
                mode = str(rng.choice(["UPI", "NEFT", "CHEQUE", "CASH"], p=[0.45, 0.3, 0.15, 0.10]))
        amt = _r2(p_amt + i_amt + c_amt)
        if mode == "CASH" and amt >= 199_000:
            mode = "NEFT"
        receipts.append({
            "lan": loan["lan"], "receipt_date": d, "receipt_amount": amt, "principal_allocated": _r2(p_amt),
            "interest_allocated": _r2(i_amt), "charges_allocated": _r2(c_amt), "receipt_mode": mode,
            "bounce_count": bounces_pending, "foreclosure_charge_amount": _r2(fc_charge), "kind": kind,
            "agent_id": str(rng.choice(agents)) if mode == "CASH" else None,
            "instalments": tuple(idxs),
        })
        principal_paid += p_amt
        charges = 0.0
        bounces_pending = 0
        for j in idxs:
            pay[j] = d

    for i in range(n):
        d = dues[i]
        if d > horizon:
            break
        arrears = [j for j in range(i) if pay[j] is None]
        k = len(arrears)
        # terminal events before presenting this instalment
        if k >= 9 and (k >= 12 or rng.random() < 0.4):
            terminal = ("WRITE_OFF", d)
            break
        if code in ("TW", "CV") and k >= 5 and rng.random() < 0.3:
            rp = d + timedelta(days=int(rng.integers(1, 20)))
            sale = rp + timedelta(days=int(rng.integers(30, 90)))
            if sale <= horizon:
                terminal = ("REPO", rp, sale)
                break
        if code in ("PL", "LAP", "MFI") and k >= 6 and rng.random() < 0.08:
            terminal = ("SETTLEMENT", d + timedelta(days=int(rng.integers(1, 20))))
            if terminal[1] > horizon:
                terminal = None
            else:
                break

        present = next_business_day(d)
        nxt = dues[i + 1] if i + 1 < n else d + timedelta(days=30)
        if k == 0:
            if rng.random() > pmiss:
                if present > horizon:
                    break
                receipt(present, [i])
            else:
                if nach and present <= horizon:
                    bounces.append({"lan": loan["lan"], "presentation_date": present, "emi_amount": inst[i],
                                    "receipt_status": "BOUNCED"})
                    charges += M.BOUNCE_CHARGE
                    bounces_pending += 1
                # may still pay late within the month
                if rng.random() < 0.55:
                    pd_ = d + timedelta(days=int(rng.integers(3, 21)))
                    if pd_ < nxt and pd_ <= horizon:
                        receipt(pd_, [i])
        else:
            if nach and present <= horizon:
                bounces.append({"lan": loan["lan"], "presentation_date": present, "emi_amount": inst[i],
                                "receipt_status": "BOUNCED"})
                charges += M.BOUNCE_CHARGE
                bounces_pending += 1
            u = rng.random()
            cure, one = (0.30, 0.35) if k < 3 else (0.12, 0.25)
            pd_ = d + timedelta(days=int(rng.integers(3, 21)))
            if pd_ < nxt and pd_ <= horizon:
                if u < cure:
                    receipt(pd_, arrears + [i])
                elif u < cure + one:
                    receipt(pd_, [arrears[0]])
        if nach and pay[i] is not None and pay[i] == present:
            bounces.append({"lan": loan["lan"], "presentation_date": present, "emi_amount": inst[i],
                            "receipt_status": "SUCCESS"})

        # foreclosure, only when fully current
        if i < n - 1 and all(pay[j] is not None for j in range(i + 1)):
            pfc = {"TW": 0.007, "CV": 0.005, "PL": 0.010, "HL": 0.004, "LAP": 0.006, "MFI": 0.003}[code]
            if rng.random() < pfc:
                f = max(pay[i], d) + timedelta(days=int(rng.integers(3, 25)))
                if f < nxt and f <= horizon:
                    pos = _r2(loan["disbursed_amount"] - principal_paid)
                    broken = _r2(pos * loan["roi_pct"] * (f - d).days / 36500)
                    no_charge = loan["rate_type"] == "FLOATING" and loan["borrower_type"] == "INDIVIDUAL" \
                        and loan["loan_purpose"] != "BUSINESS"
                    fc = 0.0 if no_charge else _r2(pos * (0.04 if loan["rate_type"] == "FIXED" else 0.02))
                    receipt(f, [], kind="FORECLOSURE", extra_principal=pos, extra_interest=broken, fc_charge=fc,
                            mode=str(rng.choice(["NEFT", "CHEQUE", "UPI"])))
                    for j in range(i + 1, n):
                        pay[j] = f
                    terminal = ("FORECLOSURE", f)
                    break

    # terminal settlement / repo sale
    if terminal and terminal[0] in ("SETTLEMENT", "REPO"):
        t = terminal[1] if terminal[0] == "SETTLEMENT" else terminal[2]
        due_unpaid = [j for j in range(n) if pay[j] is None and dues[j] <= t]
        pos = _r2(loan["disbursed_amount"] - principal_paid)
        od_int = float(sum(intr[j] for j in due_unpaid))
        gross = _r2(pos + od_int + charges)
        if terminal[0] == "SETTLEMENT":
            amt = float(round(gross * rng.uniform(0.55, 0.85), -2))
            mode = "NEFT"
        else:
            amt = float(round(pos * rng.uniform(0.40, 0.75), -2))
            mode = "REPO_SALE"
        c0, i0 = charges, od_int
        receipt(t, [], kind=terminal[0], extra_principal=pos, extra_interest=od_int, mode=mode, amount_override=amt)
        terminal = terminal + ({"gross": gross, "amount": amt, "charges": c0, "od_interest": i0, "pos_before": pos},)
        for j in range(n):
            if pay[j] is None:
                pay[j] = t
    return pay, receipts, bounces, terminal


# ----------------------------------------------------------------------------
# NPA episodes and tapes


def _npa_episodes(dues, pay, horizon: date, end: date | None):
    """List of (npa_date, upgrade_date or None)."""
    stop = min(horizon, end) if end else horizon
    unpaid_until = [(dues[j], pay[j]) for j in range(len(dues)) if dues[j] <= stop]
    cands = sorted({d + timedelta(days=91) for d, p in unpaid_until
                    if (p is None or p > d + timedelta(days=91)) and d + timedelta(days=91) <= stop})
    receipts_dates = sorted({p for _, p in unpaid_until if p is not None})
    eps, last_up = [], None
    for c in cands:
        if last_up is not None and c <= last_up:
            continue
        if eps and eps[-1][1] is None:
            break
        up = None
        for r in receipts_dates:
            if r <= c:
                continue
            if all((p is not None and p <= r) for d, p in unpaid_until if d <= r):
                up = r
                break
        if end is not None and up is not None and up >= end:
            up = None  # closing event, not an upgrade
        eps.append((c, up))
        last_up = up
        if up is None:
            break
    return eps


def _is_npa(eps, t: date):
    for s, u in eps:
        if s <= t and (u is None or t < u):
            return s
    return None


def simulate(cfg: Config) -> World:
    rng = np.random.default_rng(cfg.seed)
    ids = IdentityFactory(rng)
    br = M.branches(rng, cfg.n_branches)
    dl = M.dealers(rng, cfg.n_dealers, br)
    hr = M.employees(rng, cfg.n_employees, br, cfg.book_start)
    for i in hr.index:
        hr.at[i, "pan"] = ids.pan("P")
    # a few employees left before the window (they must not act after exit)
    leavers = hr[hr.role.isin(["OPS", "AGT"])].sample(6, random_state=cfg.seed).index
    for i in leavers:
        hr.at[i, "exit_date"] = cfg.period_start - timedelta(days=int(rng.integers(30, 400)))
        hr.at[i, "user_status"] = "INACTIVE"
    rp = M.related_parties(rng)
    rp["pan"] = [ids.pan("P") for _ in range(len(rp))]

    # employees acting on loans must be active at the time; simplest: use only stayers
    active_hr = hr[hr.user_status == "ACTIVE"]
    loans, custs = _build_loans(cfg, rng, ids, br, dl, active_hr)
    agents = active_hr[active_hr.role == "AGT"].maker_id.tolist()

    horizon = cfg.period_end
    tapes_all = month_ends(cfg.period_start, cfg.period_end)
    sched_rows, receipt_rows, nach_rows, tape_rows, closures, writeoffs, repos = [], [], [], [], [], [], []
    month_income = []
    status = {}

    for _, ln in loans.iterrows():
        loan = ln.to_dict()
        dues, prin, intr, inst = loan["_sched"]
        pay, recs, bnc, term = _simulate_behaviour(loan, rng, horizon, agents)
        for k in range(len(dues)):
            sched_rows.append((loan["lan"], k + 1, dues[k], prin[k], intr[k], inst[k]))
        receipt_rows += recs
        nach_rows += bnc

        end = None
        if term:
            end = term[1] if term[0] != "REPO" else term[2]
        all_paid_date = max(pay) if all(p is not None for p in pay) else None
        if term is None and all_paid_date is not None and all_paid_date <= horizon:
            term = ("NORMAL", all_paid_date)
            end = all_paid_date
        eps = _npa_episodes(dues, pay, horizon, end)

        # monthly roll-forward from disbursement month to horizon
        disb = loan["disbursement_date"]
        recs_df = sorted(recs, key=lambda r: r["receipt_date"])
        prev_T, prev_pos, acc_open, prev_npa = None, 0.0, 0.0, False
        last_T = min(month_end(end), month_end(horizon)) if end else month_end(horizon)
        for T in month_ends(disb, last_T):
            start = prev_T if prev_T else disb - timedelta(days=1)
            in_month = [r for r in recs_df if start < r["receipt_date"] <= T]
            coll_int = sum(r["interest_allocated"] for r in in_month)
            coll_prin = sum(r["principal_allocated"] for r in in_month)
            closed_in_month = end is not None and end <= T
            npa_start = _is_npa(eps, T) if not closed_in_month else None
            pos = _r2(loan["disbursed_amount"] - sum(r["principal_allocated"] for r in recs_df if r["receipt_date"] <= T))
            unpaid = [j for j in range(len(dues)) if dues[j] <= T and (pay[j] is None or pay[j] > T)]
            od_p = _r2(sum(prin[j] for j in unpaid))
            od_i = _r2(sum(intr[j] for j in unpaid))
            dpd = (T - dues[unpaid[0]]).days if unpaid else 0
            days = (T - start).days
            open_for_int = prev_pos if prev_T else loan["disbursed_amount"]
            if closed_in_month:
                closing, income, reversal = 0.0, _r2(0.0 - acc_open + coll_int), 0.0
            elif npa_start:
                reversal = acc_open if not prev_npa else 0.0
                income = _r2(coll_int)
                closing = 0.0
            else:
                past = [d for d in dues if d <= T]
                last_due = past[-1] if past else disb
                fut = [j for j in range(len(dues)) if dues[j] > T]
                if fut:
                    j = fut[0]
                    per = (dues[j] - last_due).days
                    not_due = intr[j] * (T - last_due).days / per
                else:
                    not_due = 0.0
                closing = _r2(od_i + not_due)
                o = 0.0 if prev_npa else acc_open
                reversal = 0.0
                income = _r2(closing - o + coll_int)
            month_income.append((loan["lan"], loan["product_code"], T, income, closed_in_month))
            if closed_in_month:
                break
            stage = 3 if npa_start else (2 if dpd > 30 else 1)
            accrued = closing
            ead = _r2(pos + accrued)
            prov = _r2(ead * M.weighted_pd(loan["product_code"], stage) * M.LGD[loan["product_code"]] / 10000)
            if T in tapes_all:
                if npa_start:
                    age = (T - npa_start).days
                    aclass = "SUB" if age <= 365 else ("DBT" if age <= 365 * 4 else "LOSS")
                else:
                    aclass = "STD"
                upg = None
                for _s, u in eps:
                    if u is not None and u <= T and (prev_T is None or u > prev_T):
                        upg = u
                tape_rows.append({
                    "lan": loan["lan"], "as_on_date": T, "outstanding_principal": pos, "accrued_interest": accrued,
                    "dpd": dpd, "stage": f"STAGE{stage}", "provision_amount": prov,
                    "opening_principal": _r2(prev_pos) if prev_T else 0.0, "ead_amount": ead,
                    "accrued_not_due_interest": _r2(accrued - od_i) if not npa_start else 0.0,
                    "overdue_principal": od_p, "overdue_interest": od_i, "overdue_amount": _r2(od_p + od_i),
                    "roi_pct": loan["roi_pct"], "product_code": loan["product_code"],
                    "branch_code": loan["branch_code"], "customer_id": loan["customer_id"],
                    "npa_flag": bool(npa_start), "asset_class": aclass, "disbursement_date": disb,
                    "disbursed_amount": loan["disbursed_amount"], "assignment_flag": False,
                    "restructure_flag": False, "loan_status": "ACTIVE",
                    "npa_date": npa_start, "upgrade_date": upg,
                    # interest file
                    "interest_income": income, "int_opening_principal": open_for_int, "accrual_days": days,
                    "interest_accrued": income if not npa_start else 0.0, "interest_collected": _r2(coll_int),
                    "interest_reversed": _r2(reversal), "opening_accrued_interest": _r2(acc_open),
                    "principal_collected": _r2(coll_prin),
                })
            prev_T, prev_pos, acc_open, prev_npa = T, pos, accrued, bool(npa_start)

        # terminal records
        if term:
            kind = term[0]
            st = {"NORMAL": "CLOSED", "FORECLOSURE": "CLOSED", "SETTLEMENT": "CLOSED",
                  "WRITE_OFF": "WRITTEN_OFF", "REPO": "WRITTEN_OFF"}[kind]
            status[loan["lan"]] = (st, end)
            npa_dt = eps[-1][0] if eps and eps[-1][1] is None else None
            if kind in ("NORMAL", "FORECLOSURE", "SETTLEMENT"):
                last = recs_df[-1]
                gross = term[2]["gross"] if kind == "SETTLEMENT" else last["receipt_amount"]
                closures.append({
                    "lan": loan["lan"], "closure_date": end, "closure_type": kind,
                    "outstanding_at_closure": _r2(gross),
                    "noc_date": end + timedelta(days=int(rng.integers(0, 8))),
                    "doc_release_date": end + timedelta(days=int(rng.integers(1, 21))),
                    "settlement_amount": term[2]["amount"] if kind == "SETTLEMENT" else None,
                    "waiver_amount": _r2(term[2]["gross"] - term[2]["amount"]) if kind == "SETTLEMENT" else 0.0,
                    "foreclosure_charge_amount": last["foreclosure_charge_amount"] if kind == "FORECLOSURE" else 0.0,
                    "interest_income": month_income[-1][3],
                    "approval_ref": f"OTS/{end.year}/{len(closures) + 1:05d}" if kind == "SETTLEMENT" else None,
                    "customer_id": loan["customer_id"],
                })
            elif kind == "WRITE_OFF":
                pos = _r2(loan["disbursed_amount"] - sum(r["principal_allocated"] for r in recs_df))
                writeoffs.append({"lan": loan["lan"], "write_off_date": end, "write_off_amount": pos,
                                  "recovery_amount": float(round(pos * rng.choice([0, 0, 0.02, 0.05]), 2)),
                                  "approval_ref": f"WO/{end.year}/{len(writeoffs) + 1:05d}", "npa_date": npa_dt,
                                  "write_off_type": "TECHNICAL"})
            else:  # REPO
                info = term[3]
                short = _r2(info["pos_before"] - recs_df[-1]["principal_allocated"])
                writeoffs.append({"lan": loan["lan"], "write_off_date": end, "write_off_amount": short,
                                  "recovery_amount": 0.0, "approval_ref": f"WO/{end.year}/{len(writeoffs) + 1:05d}",
                                  "npa_date": npa_dt, "write_off_type": "REPO_SHORTFALL"})
                repos.append({"lan": loan["lan"], "repossession_date": term[1],
                              "sale_proceeds_amount": info["amount"], "outstanding_principal": info["pos_before"],
                              "interest_income": month_income[-1][3], "closure_date": end, "sale_date": end,
                              "valuation_amount": float(round(info["amount"] * rng.uniform(1.0, 1.15), -2))})

    loans["loan_status"] = [status.get(l, ("ACTIVE", None))[0] for l in loans.lan]
    loans["closure_date"] = [status.get(l, (None, None))[1] if status.get(l, ("ACTIVE",))[0] == "CLOSED" else None
                             for l in loans.lan]

    t = World(cfg)
    t.tables.update({
        "_branches": br, "_dealers": dl, "_hr": hr, "_related": rp, "_loans": loans, "_customers": custs,
        "_schedule": pd.DataFrame(sched_rows, columns=["lan", "instalment_no", "due_date", "principal_due",
                                                       "interest_due", "emi_amount"]),
        "_receipts": pd.DataFrame(receipt_rows), "_nach": pd.DataFrame(nach_rows),
        "_tapes": pd.DataFrame(tape_rows), "_closures": pd.DataFrame(closures),
        "_writeoffs": pd.DataFrame(writeoffs), "_repos": pd.DataFrame(repos),
        "_month_income": pd.DataFrame(month_income, columns=["lan", "product_code", "as_on_date", "income", "closed"]),
    })
    _post_process(t, rng, ids)
    return t


def _post_process(w: World, rng, ids: IdentityFactory):
    """Give repeat customers to some borrowers whose loans stayed clean, and
    assign a small pool of loans (direct assignment) before the window."""
    cfg = w.cfg
    loans, custs, tapes = w["_loans"], w["_customers"], w["_tapes"]
    ever_npa = set(tapes.loc[tapes.npa_flag, "lan"])
    ever_dpd = set(tapes.loc[tapes.dpd > 0, "lan"])
    clean = loans[~loans.lan.isin(ever_npa | ever_dpd) & (loans.loan_status != "WRITTEN_OFF")]
    # 6% of clean loans become a second loan of another clean customer in the same branch & product family
    movers = clean.sample(frac=0.06, random_state=cfg.seed)
    moved, hosts = [], set()
    for i, ln in movers.iterrows():
        pool = clean[(clean.branch_code == ln.branch_code) & (clean.lan != ln.lan)
                     & (clean.disbursement_date < ln.disbursement_date - timedelta(days=200))]
        if pool.empty:
            continue
        host = pool.iloc[int(rng.integers(0, len(pool)))]
        if host.customer_id in moved or ln.customer_id in moved or ln.customer_id in hosts:
            continue
        moved.append(ln.customer_id)
        hosts.add(host.customer_id)
        loans.at[i, "customer_id"] = host.customer_id
        tapes.loc[tapes.lan == ln.lan, "customer_id"] = host.customer_id
        cl = w["_closures"]
        if len(cl):
            cl.loc[cl.lan == ln.lan, "customer_id"] = host.customer_id
    custs = custs[~custs.customer_id.isin(moved)].reset_index(drop=True)
    # guarantors: 20% of HL/LAP borrowers are guaranteed by another (clean) customer
    hl = loans[loans.product_code.isin(["HL", "LAP"])].customer_id.unique()
    others = custs.customer_id.tolist()
    for c in hl:
        if rng.random() < 0.2:
            g = others[int(rng.integers(0, len(others)))]
            if g != c:
                custs.loc[custs.customer_id == c, "guarantor_id"] = g

    # Direct assignment: 2% of active, never-overdue TW/PL loans disbursed >= 12 months before the window
    elig = loans[(loans.loan_status == "ACTIVE") & loans.product_code.isin(["TW", "PL", "HL"])
                 & ~loans.lan.isin(ever_dpd)
                 & (loans.disbursement_date < cfg.period_start - timedelta(days=365))]
    da = elig.sample(n=min(len(elig), max(5, len(loans) // 50)), random_state=cfg.seed + 1)
    loans.loc[da.index, "assignment_flag"] = True
    loans.loc[da.index, "loan_status"] = "ASSIGNED"
    a_date = date(cfg.period_start.year, cfg.period_start.month, 1) - timedelta(days=45)
    a_date = next_business_day(a_date)
    w.tables["_assigned"] = da.assign(assignment_date=a_date)
    w.tables["_tapes"] = tapes[~tapes.lan.isin(da.lan)].reset_index(drop=True)
    w.tables["_customers"] = custs
    w.tables["_loans"] = loans
