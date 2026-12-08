"""Reference implementations of a subset of A20/A21 checks.

These are *not* the app's check engine. They exist to prove the generator:
on clean data every function returns nothing, and on planted data each
returns exactly the entities recorded in the truth file. They also document,
in executable form, the conventions the clean data follows (docs/CONVENTIONS.md).

Each check takes the dict of standard-named reports and returns a set of
entity ids (usually LANs).
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import masters as M
from . import spec
from .calendar_util import add_months, month_end

CHECKS = {}


def check(ref):
    def deco(fn):
        CHECKS[ref] = fn
        return fn
    return deco


def _d(s):
    return pd.to_datetime(s, errors="coerce")


def _lm(R):
    return R["Loan Master"].drop_duplicates("lan").set_index("lan")


def TS(x):
    return pd.Timestamp(x)


def _tapes(R, name="EAD"):
    df = R[name]
    dates = sorted(df.as_on_date.unique())
    return df, dates


# ------------------------------------------------------------------ DCI


@check("DCI-01")
def dci_01(R, cfg):
    log = R["Data Extraction Log"].set_index("report_name")
    from .reports import control_column
    out = set()
    for rep, row in log.iterrows():
        df = R[rep]
        cc = control_column(rep)
        if len(df) != row.record_count:
            out.add(rep)
        elif cc and abs(pd.to_numeric(df[cc], errors="coerce").sum() - (row.control_total_amount or 0)) > 1:
            out.add(rep)
    return out


@check("DCI-02")
def dci_02(R, cfg):
    out = set()
    for rep in ("Loan Master", "Disbursement Report", "EAD", "Collection Report", "NPA Report"):
        df = R[rep]
        cols = [c["column"] for c in spec.report_columns(rep)
                if c["required"] in ("Key", "Y") and c["scope"] != "Advanced"]
        bad = df[cols].isna().any(axis=1)
        key = "receipt_no" if rep == "Collection Report" else "lan"
        out |= set(df.loc[bad, key].astype(str))
    return out


@check("DCI-03")
def dci_03(R, cfg):
    out = set()
    for rep in ("Loan Master", "Disbursement Report", "Customer Master"):
        key = [c["column"] for c in spec.report_columns(rep) if c["required"] == "Key"]
        df = R[rep]
        out |= set(df.loc[df.duplicated(key, keep=False), key[0]].astype(str))
    for rep in ("EAD",):
        df = R[rep]
        out |= set(df.loc[df.duplicated(["lan", "as_on_date"], keep=False), "lan"])
    return out


@check("DCI-04")
def dci_04(R, cfg):
    lm = R["Loan Master"]
    a = lm[lm.asset_id.notna() & lm.loan_status.isin(["ACTIVE"])]
    return set(a.loc[a.duplicated("asset_id", keep=False), "lan"])


@check("DCI-05")
def dci_05(R, cfg):
    lm = R["Loan Master"]
    out = set()
    for series, g in lm.groupby(lm.lan.str[:5]):
        nums = sorted(int(x) for x in g.lan.str[5:] if x.isdigit())
        missing = sorted(set(range(1, nums[-1] + 1)) - set(nums))
        width = len(g.lan.iloc[0]) - 5
        out |= {f"{series}{m:0{width}d}" for m in missing}
    return out


LAN_RE = re.compile(r"^(TW|CV|PL|HL|MF|LP)\d{10}$")
PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
MOB_RE = re.compile(r"^[6-9]\d{9}$")
PIN_RE = re.compile(r"^\d{6}$")


@check("DCI-06")
def dci_06(R, cfg):
    out = set(x for x in R["Loan Master"].lan if not LAN_RE.match(str(x)))
    cm = R["Customer Master"]
    bad = ~cm.pan.astype(str).str.match(PAN_RE) | ~cm.mobile_no.astype(str).str.match(MOB_RE) \
        | ~cm.pin_code.astype(str).str.match(PIN_RE)
    out |= set(cm.loc[bad, "customer_id"])
    lm = R["Loan Master"]
    for c in ("sanction_date", "disbursement_date", "first_emi_date", "maturity_date"):
        dd = _d(lm[c])
        out |= set(lm.loc[dd.isin([pd.Timestamp(1900, 1, 1), pd.Timestamp(1970, 1, 1), pd.Timestamp(9999, 12, 31)]), "lan"])
    return out


@check("DCI-07")
def dci_07(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    cap = lm.product_code.map(pm.max_roi_pct)
    bad = (lm.disbursed_amount <= 0) | (lm.sanction_amount <= 0) | (lm.roi_pct <= 0) | (lm.roi_pct > cap) \
        | (lm.tenure_months <= 0) | ((lm.emi_amount <= 0) & (lm.loan_status == "ACTIVE"))
    return set(lm.loc[bad, "lan"])


@check("DCI-08")
def dci_08(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"]
    brs = set(R["Branch Master"].branch_code)
    bad = ~lm.product_code.isin(pm.product_code) | ~lm.branch_code.isin(brs) | \
        (lm.scheme_code.notna() & ~lm.scheme_code.isin(pm.scheme_code))
    return set(lm.loc[bad, "lan"])


@check("DCI-09")
def dci_09(R, cfg):
    d = R["Disbursement Report"]
    dd = _d(d.disbursement_date)
    out = set(d.loc[(dd < TS(cfg.period_start)) | (dd > TS(cfg.period_end)), "lan"])
    log = R["Data Extraction Log"]
    out |= set(log.loc[_d(log.as_on_date) != TS(cfg.period_end), "report_name"])
    return out


@check("DCI-10")
def dci_10(R, cfg):
    s = R["Repayment Schedule"]
    lm = _lm(R)
    g = s.groupby("lan")
    sums = g.principal_due.sum()
    cnt = g.size()
    out = set()
    for lan in sums.index:
        if lan not in lm.index:
            continue
        x = lm.loc[lan]
        if abs(sums[lan] - x.disbursed_amount) > 1 or cnt[lan] != x.tenure_months:
            out.add(lan)
    emi_var = s.sort_values(["lan", "instalment_no"]).groupby("lan").emi_amount.apply(
        lambda v: v.iloc[:-1].nunique() > 1 if len(v) > 1 else False)
    out |= set(emi_var[emi_var].index)
    return out


@check("DCI-12")
def dci_12(R, cfg):
    cm = R["Customer Master"].set_index("customer_id")
    lm = R["Loan Master"]
    kyc = lm.customer_id.map(cm.kyc_date)
    bad = (_d(kyc) > _d(lm.disbursement_date)) | lm.customer_id.map(cm.pan).isna() | lm.customer_id.map(cm.ckyc_no).isna()
    return set(lm.loc[bad, "lan"])


# ------------------------------------------------------------------ CR


def _last(R, name="EAD"):
    df = R[name]
    return df[df.as_on_date == max(df.as_on_date)]


def _excluded(R):
    lm = R["Loan Master"]
    cl = set(R["Closed Loan List"].lan)
    wo = set(R["Write-off Register"].lan)
    asg = set(lm.loc[lm.assignment_flag.astype(bool), "lan"])
    return cl | wo | asg


@check("CR-01")
def cr_01(R, cfg):
    d = R["Disbursement Report"]
    return set(d.lan) - set(_last(R).lan) - _excluded(R)


@check("CR-02")
def cr_02(R, cfg):
    e = R["EAD"]
    lm = _lm(R)
    out = set(e.lan) - set(lm.index)
    inwin = e[(_d(e.disbursement_date) >= TS(cfg.period_start))]
    out |= set(inwin.lan) - set(R["Disbursement Report"].lan)
    return out


@check("CR-03")
def cr_03(R, cfg):
    lm = R["Loan Master"]
    act = set(lm.loc[lm.loan_status == "ACTIVE", "lan"])
    return act - set(_last(R).lan) - set(R["Closed Loan List"].lan)


@check("CR-04")
def cr_04(R, cfg):
    e = R["EAD"]
    cl = R["Closed Loan List"].set_index("lan")
    m = e[e.lan.isin(cl.index)]
    out = set(m.loc[(_d(m.as_on_date) >= _d(m.lan.map(cl.closure_date))) & (m.outstanding_principal > 0), "lan"])
    z = _last(R)
    out |= set(z.loc[z.outstanding_principal <= 0, "lan"]) - set(cl.index)
    return out


@check("CR-05")
def cr_05(R, cfg):
    e, i = R["EAD"], R["Interest File"]
    ek = set(zip(e.loc[e.outstanding_principal > 0, "lan"], e.loc[e.outstanding_principal > 0, "as_on_date"]))
    ik = set(zip(i.lan, i.as_on_date))
    return {l for l, _ in (ek - ik)} | {l for l, _ in (ik - set(zip(e.lan, e.as_on_date)))}


@check("CR-06")
def cr_06(R, cfg):
    return set(R["Collection Report"].lan) - set(R["Loan Master"].lan)


@check("CR-07")
def cr_07(R, cfg):
    e = R["EAD"][["lan", "as_on_date", "npa_flag", "dpd"]]
    n = R["NPA Report"][["lan", "as_on_date", "npa_flag", "dpd"]]
    m = e.merge(n, on=["lan", "as_on_date"], how="left", suffixes=("", "_n"))
    out = set(m.loc[m.npa_flag_n.notna() & (m.npa_flag != m.npa_flag_n.astype("boolean")), "lan"])
    out |= set(m.loc[m.npa_flag_n.isna() & (m.dpd > 0), "lan"])
    out |= set(e.loc[(e.dpd > 90) & ~e.npa_flag.astype(bool), "lan"])
    out |= set(n.loc[(n.dpd > 90) & ~n.npa_flag.astype(bool), "lan"])
    return out


@check("CR-08")
def cr_08(R, cfg):
    lm = _lm(R)
    out = set()
    e = R["EAD"]
    for c in ("customer_id", "product_code", "branch_code", "roi_pct", "disbursed_amount"):
        out |= set(e.loc[e[c].values != e.lan.map(lm[c]).values, "lan"])
    out |= set(e.loc[_d(e.disbursement_date).values != _d(e.lan.map(lm.disbursement_date)).values, "lan"])
    d = R["Disbursement Report"]
    for c in ("customer_id", "product_code", "branch_code", "sanction_amount"):
        out |= set(d.loc[d[c].values != d.lan.map(lm[c]).values, "lan"])
    return out


@check("CR-09")
def cr_09(R, cfg):
    wo = R["Write-off Register"].set_index("lan")
    e = R["EAD"]
    m = e[e.lan.isin(wo.index)]
    return set(m.loc[_d(m.as_on_date) >= _d(m.lan.map(wo.write_off_date)), "lan"])


@check("CR-11")
def cr_11(R, cfg):
    e = R["EAD"]
    c = R["CIC Submission File"]
    m = c.merge(e[["lan", "as_on_date", "outstanding_principal", "dpd", "asset_class"]], on=["lan", "as_on_date"],
                how="left")
    act = m[m.reported_status == "ACTIVE"]
    bad = act.outstanding_principal.isna() | (abs(act.reported_outstanding - act.outstanding_principal) > 1) | \
        (act.reported_dpd != act.dpd) | (act.reported_asset_class != act.asset_class)
    out = set(act.loc[bad, "lan"])
    cl = set(R["Closed Loan List"].lan)
    out |= set(act.loc[act.lan.isin(cl) & act.outstanding_principal.isna(), "lan"])
    return out


@check("CR-12")
def cr_12(R, cfg):
    e, dates = _tapes(R)
    sets = [set(e.loc[e.as_on_date == t, "lan"]) for t in dates]
    out = set()
    for i in range(1, len(sets) - 1):
        for j in range(i + 1, len(sets)):
            out |= (sets[i - 1] & sets[j]) - sets[i]
    return out


@check("CR-13")
def cr_13(R, cfg):
    e, dates = _tapes(R)
    out = set()
    cols = ["customer_id", "product_code", "disbursed_amount", "disbursement_date"]
    for a, b in zip(dates, dates[1:]):
        x = e[e.as_on_date == a].set_index("lan")
        y = e[e.as_on_date == b].set_index("lan")
        common = x.index.intersection(y.index)
        for c in cols:
            out |= set(common[(x.loc[common, c].astype(str) != y.loc[common, c].astype(str)).values])
        lm = _lm(R)
        fixed = common[(common.map(lm.rate_type) == "FIXED")]
        out |= set(fixed[(x.loc[fixed, "roi_pct"] != y.loc[fixed, "roi_pct"]).values])
    return out


# ------------------------------------------------------------------ DL


@check("DL-01")
def dl_01(R, cfg):
    lm = R["Loan Master"]
    return set(lm.loc[_d(lm.disbursement_date) < _d(lm.sanction_date), "lan"])


@check("DL-02")
def dl_02(R, cfg):
    lm = R["Loan Master"]
    return set(lm.loc[_d(lm.sanction_date) < _d(lm.application_date), "lan"])


@check("DL-03")
def dl_03(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    gap = (pd.to_datetime(lm.first_emi_date) - pd.to_datetime(lm.disbursement_date)).dt.days
    return set(lm.loc[(gap <= 0) | (gap > lm.product_code.map(pm.max_first_emi_gap_days)), "lan"])


@check("DL-04")
def dl_04(R, cfg):
    lm = R["Loan Master"]
    return set(lm.loc[_d(lm.interest_start_date) != _d(lm.disbursement_date), "lan"])


@check("DL-05")
def dl_05(R, cfg):
    lm = R["Loan Master"]
    exp = [TS(add_months(f, int(t) - 1)) for f, t in zip(_d(lm.first_emi_date), lm.tenure_months)]
    return set(lm.loc[np.array(exp) != _d(lm.maturity_date).values, "lan"])


@check("DL-06")
def dl_06(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    launch = _d(lm.product_code.map(pm.product_launch_date))
    out = set()
    for c in ("disbursement_date", "sanction_date"):
        dd = _d(lm[c])
        out |= set(lm.loc[(dd > TS(cfg.period_end)) | (dd < launch) | (dd < pd.Timestamp(2000, 1, 1)), "lan"])
    return out


@check("DL-07")
def dl_07(R, cfg):
    lm = R["Loan Master"]
    cd = _d(lm.closure_date)
    bad = (lm.loan_status == "CLOSED") & cd.isna()
    bad |= (lm.loan_status == "ACTIVE") & cd.notna()
    bad |= cd.notna() & ((cd < _d(lm.disbursement_date)) | (cd > TS(cfg.period_end)))
    return set(lm.loc[bad, "lan"])


@check("DL-09")
def dl_09(R, cfg):
    c = R["Collection Report"]
    lm = _lm(R)
    rd = _d(c.receipt_date)
    bad = (rd < _d(c.lan.map(lm.disbursement_date))) | (rd > _d(c.lan.map(lm.closure_date)))
    return set(c.loc[bad, "lan"])


@check("DL-10")
def dl_10(R, cfg):
    n = R["NPA Report"]
    lm = _lm(R)
    x = n[n.npa_flag.astype(bool)]
    nd = _d(x.npa_date)
    bad = nd.isna() | (nd <= _d(x.lan.map(lm.first_emi_date))) | (nd > _d(x.as_on_date))
    # first day above 90: dpd at tape = (tape - npa_date) + 91 while the same arrears run unpaid
    exp_dpd = (pd.to_datetime(x.as_on_date) - pd.to_datetime(x.npa_date)).dt.days + 91
    bad |= (x.dpd > exp_dpd)
    return set(x.loc[bad, "lan"])


@check("DL-11")
def dl_11(R, cfg):
    wo = R["Write-off Register"]
    lm = _lm(R)
    bad = _d(wo.write_off_date) <= _d(wo.npa_date)
    bad |= _d(wo.npa_date) <= _d(wo.lan.map(lm.disbursement_date))
    out = set(wo.loc[bad, "lan"])
    rp = R["Repossession Register"]
    n = R["NPA Report"].groupby("lan").npa_date.min()
    w2 = wo.set_index("lan").npa_date
    first_npa = rp.lan.map(w2).fillna(rp.lan.map(n))
    out |= set(rp.loc[_d(rp.repossession_date) <= _d(first_npa), "lan"])
    return out


@check("DL-12")
def dl_12(R, cfg):
    lm = R["Loan Master"]
    cm = R["Customer Master"].set_index("customer_id")
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    dob = pd.to_datetime(lm.customer_id.map(cm.birth_date))
    age_d = (pd.to_datetime(lm.disbursement_date) - dob).dt.days / 365.25
    age_m = (pd.to_datetime(lm.maturity_date) - dob).dt.days / 365.25
    bad = (age_d < lm.product_code.map(pm.min_age_years)) | (age_m > lm.product_code.map(pm.max_age_at_maturity_years))
    return set(lm.loc[bad, "lan"])


@check("DL-13")
def dl_13(R, cfg):
    d = R["Disbursement Report"]
    dd = _d(d.disbursement_date)
    hol = set(_d(R["Holiday Calendar"].loc[R["Holiday Calendar"].state == "ALL", "holiday_date"]))
    return set(d.loc[[x.weekday() == 6 or x in hol for x in dd], "lan"])


@check("DL-14")
def dl_14(R, cfg):
    lm = R["Loan Master"]
    m = _d(lm.maturity_date)
    return set(lm.loc[(m <= _d(lm.disbursement_date)) | (m <= _d(lm.sanction_date)), "lan"])


@check("DL-18")
def dl_18(R, cfg):
    n = R["NPA Report"]
    x = n[n.npa_flag.astype(bool)].sort_values("as_on_date")
    g = x.groupby("lan").npa_date.nunique()
    return set(g[g > 1].index)


# ------------------------------------------------------------------ AC


@check("AC-01")
def ac_01(R, cfg):
    lm = R["Loan Master"]
    out = set(lm.loc[lm.disbursed_amount > lm.sanction_amount, "lan"])
    exp = lm.sanction_amount - lm.processing_fee.fillna(0) - lm.insurance_amount.fillna(0) - \
        lm.other_charges.fillna(0) - lm.advance_emi_deducted.fillna(0) - lm.subvention_amount.fillna(0)
    out |= set(lm.loc[(exp - lm.net_disbursed_amount).abs() > 1, "lan"])
    return out


@check("AC-02")
def ac_02(R, cfg):
    d = R["Disbursement Report"]
    t = d.groupby("lan").agg(s=("tranche_amount", "sum"), sanc=("sanction_amount", "max"))
    return set(t[t.s > t.sanc + 1].index)


@check("AC-04")
def ac_04(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    cap = lm.product_code.map(pm.max_ltv_pct)
    sec = lm.asset_cost.notna() & (cap > 0)
    ltv = lm.sanction_amount / lm.asset_cost * 100
    return set(lm.loc[sec & ((ltv > cap) | (lm.sanction_amount > lm.asset_cost)), "lan"])


@check("AC-05")
def ac_05(R, cfg):
    lm = R["Loan Master"]
    r = lm.roi_pct / 1200
    emi = lm.disbursed_amount * r / (1 - (1 + r) ** (-lm.tenure_months))
    return set(lm.loc[(emi - lm.emi_amount).abs() > 1, "lan"])


@check("AC-06")
def ac_06(R, cfg):
    lm = _lm(R)
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    out = set()
    for rep in ("EAD", "Interest File"):
        df = R[rep]
        out |= set(df.loc[(df.roi_pct - df.lan.map(lm.roi_pct)).abs() > 0.001, "lan"])
    x = lm.reset_index()
    out |= set(x.loc[(x.roi_pct < x.product_code.map(pm.min_roi_pct)) |
                     (x.roi_pct > x.product_code.map(pm.max_roi_pct)), "lan"])
    return out


@check("AC-07")
def ac_07(R, cfg):
    lm = R["Loan Master"]
    pm = R["Product Master / Rate Grid"].set_index("product_code")
    f, m = _d(lm.first_emi_date), _d(lm.maturity_date)
    ten = np.array([(b.year - a.year) * 12 + b.month - a.month + 1 for a, b in zip(f, m)])
    bad = (ten != lm.tenure_months.values) | (lm.tenure_months < lm.product_code.map(pm.min_tenure_months)) | \
        (lm.tenure_months > lm.product_code.map(pm.max_tenure_months))
    return set(lm.loc[bad, "lan"])


@check("AC-09")
def ac_09(R, cfg):
    e = R["EAD"]
    return set(e.loc[e.outstanding_principal > e.disbursed_amount + 1, "lan"])


@check("AC-11")
def ac_11(R, cfg):
    lm = R["Loan Master"]
    am = R["Authority Matrix"].set_index("approval_level")
    out = set(lm.loc[lm.sanction_amount > lm.approval_level.map(am.max_sanction_amount), "lan"])
    return out


@check("AC-12")
def ac_12(R, cfg):
    r = R["Rate Reset Log"]
    return set(r.loc[(r.benchmark_pct + r.spread_pct - r.roi_after_pct).abs() > 0.001, "lan"])


@check("AC-13")
def ac_13(R, cfg):
    from .reports import _xirr_vec
    k = R["KFS"]
    lm = _lm(R)
    s = R["Repayment Schedule"]
    sg = {l: g for l, g in s[s.lan.isin(k.lan)].groupby("lan")}
    out = set()
    for x in k.itertuples():
        if x.lan not in sg:
            continue
        L = lm.loc[x.lan]
        net = L.disbursed_amount - L.processing_fee - L.insurance_amount - L.other_charges
        g = sg[x.lan]
        disb = pd.Timestamp(L.disbursement_date)
        flows = np.concatenate([[-net], g.emi_amount.to_numpy()])
        t = np.array([0.0] + [(pd.Timestamp(d) - disb).days / 365.0 for d in g.due_date])
        apr = _xirr_vec(flows, t) * 100
        if abs(apr - x.kfs_apr_pct) > 0.05 or abs(L.processing_fee - x.processing_fee) > 1:
            out.add(x.lan)
    return out


# ------------------------------------------------------------------ RR


@check("RR-01")
def rr_01(R, cfg):
    e, dates = _tapes(R)
    c = R["Collection Report"]
    out = set()
    prev = None
    for t in dates:
        cur = e[e.as_on_date == t].set_index("lan")
        lo = TS(month_end(add_months(t, -1)))
        cm = c[(_d(c.receipt_date) > lo) & (_d(c.receipt_date) <= t)].groupby("lan").principal_allocated.sum()
        opening = cur.opening_principal
        new = _d(cur.disbursement_date) > lo
        exp = opening + np.where(new, cur.disbursed_amount, 0) - cur.index.map(cm).fillna(0)
        out |= set(cur.index[(exp - cur.outstanding_principal).abs() > 1])
        if prev is not None:
            both = cur.index.intersection(prev.index)
            out |= set(both[(cur.loc[both, "opening_principal"] - prev.loc[both, "outstanding_principal"]).abs() > 1])
        prev = cur
    return out


@check("RR-05")
def rr_05(R, cfg):
    e = R["EAD"]
    tb = R["GL/TB"]
    out = set()
    for (t, p), g in e.groupby(["as_on_date", "product_code"]):
        b = tb[(tb.as_on_date == t) & (tb.product_code == p)].set_index("gl_code").gl_balance
        if abs(b.get("110100", 0) - g.outstanding_principal.sum()) > 1 or \
                abs(b.get("110200", 0) - g.accrued_interest.sum()) > 1 or \
                abs(b.get("119100", 0) + g.provision_amount.sum()) > 1:
            out.add(f"{p}|{pd.Timestamp(t).date()}")
    return out


@check("RR-06")
def rr_06(R, cfg):
    i = R["Interest File"]
    d = i.opening_accrued_interest + i.interest_income - i.interest_collected - i.interest_reversed - i.accrued_interest
    out = set(i.loc[d.abs() > 1, "lan"])
    e = R["EAD"].set_index(["lan", "as_on_date"]).accrued_interest
    e = e[~e.index.duplicated()]
    k = list(zip(i.lan, i.as_on_date))
    ev = e.reindex(k).values
    out |= set(i.loc[pd.notna(ev) & ((i.accrued_interest.values - ev) != 0), "lan"])
    return out


@check("RR-09")
def rr_09(R, cfg):
    d = R["Disbursement Report"]
    b = R["Bank Statement"]
    deb = b[b.debit_amount > 0].set_index("utr_no")
    out = set()
    for x in d.itertuples():
        if x.utr_no not in deb.index:
            out.add(x.lan)
            continue
        y = deb.loc[x.utr_no]
        if isinstance(y, pd.DataFrame):
            out.add(x.lan)
            continue
        if abs(y.debit_amount - x.net_disbursed_amount) > 1 or TS(y.txn_date) != TS(x.disbursement_date):
            out.add(x.lan)
    um = deb[~deb.index.isin(d.utr_no)]
    out |= {l if isinstance(l, str) else u for u, l in zip(um.index, um.lan)}
    return out


@check("RR-10")
def rr_10(R, cfg):
    d = R["Disbursement Report"].drop_duplicates("lan").set_index("lan")
    p = R["Penny-check Report"].drop_duplicates("lan").set_index("lan")
    out = set(d.index) - set(p.index)
    both = d.index.intersection(p.index)
    out |= set(both[(p.loc[both, "penny_drop_status"] != "SUCCESS").values |
                    (p.loc[both, "bank_account_no"].astype(str).values != d.loc[both, "bank_account_no"].astype(str).values)])
    return out


@check("RR-14")
def rr_14(R, cfg):
    wo = R["Write-off Register"]
    e = R["EAD"]
    out = set()
    for x in wo[_d(wo.write_off_date) >= TS(cfg.period_start)].itertuples():
        prev = e[(e.lan == x.lan) & (_d(e.as_on_date) < x.write_off_date)]
        if len(prev) and x.write_off_amount > prev.sort_values("as_on_date").outstanding_principal.iloc[-1] + 1:
            out.add(x.lan)
    return out


# ------------------------------------------------------------------ II


@check("II-03")
def ii_03(R, cfg):
    i = R["Interest File"]
    cl = R["Closed Loan List"].set_index("lan")
    m = i[i.lan.isin(cl.index)]
    return set(m.loc[_d(m.as_on_date) >= _d(m.lan.map(cl.closure_date)), "lan"])


@check("II-07")
def ii_07(R, cfg):
    i = R["Interest File"]
    e = R["EAD"].set_index(["lan", "as_on_date"])
    k = list(zip(i.lan, i.as_on_date))
    e = e[~e.index.duplicated()]
    npa = e.npa_flag.reindex(k).fillna(False).astype(bool).values
    pos = e.outstanding_principal.reindex(k).fillna(0).values
    perf = ~npa & (e.dpd.reindex(k).fillna(-1).values == 0)
    bad = (perf & (pos > 0) & (i.interest_income.values == 0)) | ((pos <= 0) & (i.interest_income.values > 0))
    return set(i.loc[bad, "lan"])


@check("II-15")
def ii_15(R, cfg):
    i = R["Interest File"]
    return set(i.loc[(i.interest_income > 0) & (i.roi_pct.isna() | (i.roi_pct == 0)), "lan"])


# ------------------------------------------------------------------ NP


@check("NP-02")
def np_02(R, cfg):
    e = R["EAD"]
    npa = e.npa_flag.astype(bool)
    exp = np.where(npa, "STAGE3", np.where(e.dpd > 30, "STAGE2", "STAGE1"))
    return set(e.loc[(e.stage != exp) | ((e.dpd > 90) & ~npa), "lan"])


@check("NP-05")
def np_05(R, cfg):
    e = R["EAD"]
    g = e.groupby(["as_on_date", "customer_id"]).npa_flag.agg(["max", "min"])
    mixed = g[(g["max"].astype(bool)) & (~g["min"].astype(bool))].reset_index()
    out = set()
    for x in mixed.itertuples():
        out |= set(e.loc[(e.as_on_date == x.as_on_date) & (e.customer_id == x.customer_id) & ~e.npa_flag.astype(bool), "lan"])
    return out


@check("NP-12")
def np_12(R, cfg):
    e = R["EAD"]
    s = e.stage.str[-1].astype(int)
    exp = [ead * M.weighted_pd(p, st) * M.LGD[p] / 10000 for ead, p, st in zip(e.ead_amount, e.product_code, s)]
    return set(e.loc[(np.array(exp) - e.provision_amount).abs() > 1, "lan"])


@check("NP-17")
def np_17(R, cfg):
    e = R["EAD"]
    npa = e.npa_flag.astype(bool)
    return set(e.loc[(npa & (e.stage != "STAGE3")) | (~npa & (e.stage == "STAGE3")), "lan"])


@check("NP-18")
def np_18(R, cfg):
    e = R["EAD"]
    return set(e.loc[e.provision_amount > e.ead_amount + 1, "lan"])


@check("NP-19")
def np_19(R, cfg):
    e = R["EAD"]
    return set(e.loc[(e.stage == "STAGE3") & (e.provision_amount.fillna(0) <= 0), "lan"])


@check("NP-20")
def np_20(R, cfg):
    e, dates = _tapes(R)
    out = set()
    for a, b in zip(dates, dates[1:]):
        x = e[e.as_on_date == a].set_index("lan").dpd
        y = e[e.as_on_date == b].set_index("lan").dpd
        c = x.index.intersection(y.index)
        out |= set(c[(y[c] - x[c]) > (pd.Timestamp(b) - pd.Timestamp(a)).days])
    return out


@check("NP-21")
def np_21(R, cfg):
    e, dates = _tapes(R)
    c = R["Collection Report"]
    out = set()
    for a, b in zip(dates, dates[1:]):
        x = e[e.as_on_date == a].set_index("lan").dpd
        y = e[e.as_on_date == b].set_index("lan").dpd
        k = x.index.intersection(y.index)
        fell = k[(x[k] - y[k]) >= 30]
        paid = set(c[(_d(c.receipt_date) > a) & (_d(c.receipt_date) <= b)].lan)
        out |= set(fell) - paid
    return out


@check("NP-23")
def np_23(R, cfg):
    e, dates = _tapes(R)
    out = set()
    for a, b in zip(dates, dates[1:]):
        x = e[e.as_on_date == a].set_index("lan")
        y = e[e.as_on_date == b].set_index("lan")
        k = x.index.intersection(y.index)
        same = (x.loc[k, "provision_amount"] == y.loc[k, "provision_amount"]) & \
            ((x.loc[k, "ead_amount"] - y.loc[k, "ead_amount"]).abs() > 1) & (x.loc[k, "provision_amount"] > 0)
        out |= set(k[same.values])
    return out


# ------------------------------------------------------------------ CL


@check("CL-01")
def cl_01(R, cfg):
    c = R["Collection Report"]
    lm = _lm(R)
    return set(c.loc[~c.lan.isin(lm.index) | (c.suspense_amount.fillna(0) > 0), "receipt_no"])


@check("CL-02")
def cl_02(R, cfg):
    c = R["Collection Report"]
    out = set(c.loc[c.duplicated(["lan", "receipt_date", "receipt_amount"], keep=False), "receipt_no"])
    u = c[c.utr_no.notna()]
    out |= set(u.loc[u.duplicated("utr_no", keep=False), "receipt_no"])
    return out


@check("CL-03")
def cl_03(R, cfg):
    c = R["Collection Report"]
    cash = c[c.receipt_mode == "CASH"].groupby(["customer_id", "receipt_date"]).receipt_amount.sum()
    return {k[0] for k in cash[cash >= 200_000].index}


@check("CL-05")
def cl_05(R, cfg):
    cl = R["Closed Loan List"]
    c = R["Collection Report"].sort_values("receipt_date")
    last = c.groupby("lan").receipt_amount.last()
    exp = cl.outstanding_at_closure - cl.lan.map(last).fillna(0) - cl.waiver_amount.fillna(0)
    return set(cl.loc[exp.abs() > 1, "lan"])


@check("CL-06")
def cl_06(R, cfg):
    cl = R["Closed Loan List"]
    noc, cd, dr = _d(cl.noc_date), _d(cl.closure_date), _d(cl.doc_release_date)
    bad = noc.isna() | (noc < cd) | ((pd.to_datetime(dr) - pd.to_datetime(cd)).dt.days > 30)
    return set(cl.loc[bad, "lan"])


# ------------------------------------------------------------------ BR / FN / IP


def _shared(df, cols, key):
    out = set()
    for c in cols:
        v = df[df[c].notna()]
        dup = v[v.duplicated(c, keep=False)]
        out |= set(dup[key])
    return out


@check("BR-02")
def br_02(R, cfg):
    return _shared(R["Customer Master"], ["bank_account_no", "mobile_no", "address", "pan", "email"], "customer_id")


@check("BR-03")
def br_03(R, cfg):
    cm = R["Customer Master"]
    rp = R["Related Party List"]
    hr = R["HR Master"]
    return set(cm.loc[cm.pan.isin(rp.pan) | cm.customer_name.isin(rp.party_name) | cm.customer_name.isin(hr.party_name),
                      "customer_id"])


@check("BR-10")
def br_10(R, cfg):
    d = R["Disbursement Report"]
    return set(d.loc[d.disbursement_mode == "CASH", "lan"])


@check("CT-01")
def ct_01(R, cfg):
    d = R["Disbursement Report"]
    bd, dd, bk = pd.to_datetime(d.booking_date), pd.to_datetime(d.disbursement_date), pd.to_datetime(d.bank_debit_date)
    bad = (bd.dt.to_period("M") != bk.dt.to_period("M")) | (dd.dt.to_period("M") != bk.dt.to_period("M"))
    return set(d.loc[bad, "lan"])


@check("IP-03")
def ip_03(R, cfg):
    out = set()
    hr = R["HR Master"].set_index("maker_id")
    for rep, dcol in (("GL Journals / Transaction Log", "entry_date"), ("Audit Trail / Change Log", "change_date")):
        df = R[rep]
        key = "voucher_no" if "voucher_no" in df else "lan"
        out |= set(df.loc[df.maker_id == df.checker_id, key])
        ex = _d(df.maker_id.map(hr.exit_date))
        out |= set(df.loc[ex.notna() & (_d(df[dcol]) > ex), key])
    return out


@check("IP-05")
def ip_05(R, cfg):
    cm = R["Customer Master"]
    hr = R["HR Master"]
    bad = cm.mobile_no.isin(hr.mobile_no) | cm.address.isin(hr.address) | cm.bank_account_no.isin(hr.bank_account_no)
    return set(cm.loc[bad, "customer_id"])


@check("FN-08")
def fn_08(R, cfg):
    a = R["Application Data"].sort_values("application_date")
    out = set()
    for _dev, g in a.groupby("device_id"):
        if len(g) < 3:
            continue
        t = g.application_date.to_numpy()
        for i in range(len(g) - 2):
            if (t[i + 2] - t[i]) <= np.timedelta64(30, "D"):
                out |= set(g.application_id.iloc[i:i + 3])
    return out


@check("RG-01")
def rg_01(R, cfg):
    c = R["CRILC Return"]
    e = R["EAD"]
    g = e.groupby(["as_on_date", "customer_id"]).agg(dpd=("dpd", "max"), npa=("npa_flag", "max")).reset_index()
    m = c.merge(g, on=["as_on_date", "customer_id"], how="left")
    exp = [("MISSING" if pd.isna(dp) else "NPA" if npa else "STD" if dp == 0 else "SMA-0" if dp <= 30
            else "SMA-1" if dp <= 60 else "SMA-2") for dp, npa in zip(m.dpd, m.npa)]
    return set(m.loc[m.sma_status != np.array(exp), "customer_id"])


@check("DT-04")
def dt_04(R, cfg):
    a = R["Assignment Register"]
    lm = _lm(R)
    held = (pd.to_datetime(a.assignment_date) - pd.to_datetime(a.lan.map(lm.disbursement_date))).dt.days
    ten = a.lan.map(lm.tenure_months)
    mhp = np.where(ten <= 24, 90, 180)
    mrr = np.where(ten <= 24, 5.0, 10.0)
    return set(a.loc[(held < mhp) | (a.retained_pct < mrr), "lan"])


def run_all(R, cfg) -> dict[str, set]:
    return {ref: fn(R, cfg) for ref, fn in CHECKS.items()}
