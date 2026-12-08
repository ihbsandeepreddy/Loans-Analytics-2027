"""Plant known exceptions into the clean reports and record them in a truth file.

Every planter changes the standard-named reports in place and records:

* one or more *truth* rows: the check ref(s) the case is planted for, the
  report, the entity (usually a LAN) and what was done; and
* the entities it *touched*, so a test can confirm that any other finding a
  check raises on planted data is explained by a planted case.

Planters pick fresh entities, so two planted cases never share a LAN or a
customer. The catalog covers every A20/A21 check that the A25 columns allow
a loan-level or report-level case for; ``coverage()`` lists the rest with the
reason they are not planted.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from . import masters as M
from . import spec
from .calendar_util import add_months, month_end

TS = pd.Timestamp


class Planter:
    def __init__(self, R: dict[str, pd.DataFrame], cfg, seed: int):
        self.R = R
        self.cfg = cfg
        self.rng = np.random.default_rng(seed)
        self.used_lan: set[str] = set()
        self.used_cust: set[str] = set()
        self.truth: list[dict] = []
        self.touched: set[str] = set()
        lm = R["Loan Master"]
        e = R["EAD"]
        self.T = e.as_on_date.max()
        self.dates = sorted(e.as_on_date.unique())
        self.T_prev = self.dates[-2]
        last = e[e.as_on_date == self.T]
        p0 = TS(cfg.period_start)
        cl = set(R["Closed Loan List"].lan)
        repeat = lm.customer_id.duplicated(keep=False)
        # customers with one loan only, to keep customer-level plants clean
        self.single = lm[~repeat]
        self.pools = {
            "active_old": lm[(lm.loan_status == "ACTIVE") & (lm.disbursement_date < p0)
                             & lm.lan.isin(last.loc[last.dpd == 0, "lan"]) & ~repeat],
            "active_new": lm[(lm.loan_status == "ACTIVE") & (lm.disbursement_date >= p0)
                             & lm.lan.isin(last.loc[last.dpd == 0, "lan"]) & ~repeat
                             & lm.lan.isin(R["Disbursement Report"].lan)],
            "closed_pre": lm[(lm.loan_status == "CLOSED") & (lm.closure_date < p0) & ~repeat],
            "closed_win": lm[lm.lan.isin(cl) & ~repeat],
            "npa_last": lm[lm.lan.isin(last.loc[last.npa_flag.astype(bool), "lan"]) & ~repeat],
            "stage2_last": lm[lm.lan.isin(last.loc[(last.stage == "STAGE2"), "lan"]) & ~repeat],
        }

    # ------------------------------------------------------------ helpers
    def pick(self, pool: str | pd.DataFrame, n: int = 1, where=None) -> list[str]:
        df = self.pools[pool] if isinstance(pool, str) else pool
        if where is not None:
            df = df[where(df)]
        df = df[~df.lan.isin(self.used_lan) & ~df.customer_id.isin(self.used_cust)]
        if len(df) < n:
            return []
        idx = self.rng.choice(len(df), size=n, replace=False)
        rows = df.iloc[sorted(idx)]
        self.used_lan |= set(rows.lan)
        self.used_cust |= set(rows.customer_id)
        return list(rows.lan)

    def cust_of(self, lan):
        lm = self.R["Loan Master"]
        return lm.loc[lm.lan == lan, "customer_id"].iloc[0]

    def add(self, refs, report, entity, desc, entity_type="lan", as_on=None, touch=()):
        for ref in ([refs] if isinstance(refs, str) else refs):
            self.truth.append({"check_ref": ref, "report": report, "entity_type": entity_type,
                               "entity_id": entity, "as_on_date": as_on, "description": desc})
        self.touched.add(str(entity))
        for t in touch:
            self.touched.add(str(t))

    def touch_lan(self, lan, *products_dates):
        """Mark a LAN plus its customer and (product|date) GL keys as touched."""
        self.touched.add(lan)
        self.touched.add(self.cust_of(lan)) if lan in set(self.R["Loan Master"].lan) else None
        for pd_ in products_dates:
            self.touched.add(pd_)

    def pkey(self, lan, t):
        lm = self.R["Loan Master"]
        p = lm.loc[lm.lan == lan, "product_code"]
        return f"{p.iloc[0]}|{t.date()}" if len(p) else ""

    def setv(self, rep, mask, col, val):
        self.R[rep].loc[mask, col] = val

    def row(self, rep, lan, t=None):
        df = self.R[rep]
        m = df.lan == lan
        if t is not None:
            m &= df.as_on_date == t
        return m

    def drop_rows(self, rep, mask):
        self.R[rep] = self.R[rep][~mask].reset_index(drop=True)

    def append_rows(self, rep, rows: pd.DataFrame):
        self.R[rep] = pd.concat([self.R[rep], rows], ignore_index=True)

    def remove_from_tape(self, lan, t):
        for rep in ("EAD", "Interest File", "NPA Report", "CIC Submission File", "EIR Schedule"):
            df = self.R[rep]
            self.drop_rows(rep, (df.lan == lan) & (df.as_on_date == t))


# ============================================================================
# planters, grouped as in A20 / A21. Each returns nothing; it records truth.


def plant_all(P: Planter):
    R, T, Tp = P.R, P.T, P.T_prev
    lm = R["Loan Master"]

    # ---------------- 1. Data completeness & integrity
    for lan in P.pick("closed_pre", 2):
        P.setv("Loan Master", lm.lan == lan, "loan_purpose", None)
        P.add("DCI-02", "Loan Master", lan, "Mandatory field loan_purpose left blank")
    c = R["Collection Report"]
    rn = c.loc[c.lan.isin(P.pick("active_old", 1)), "receipt_no"].iloc[0]
    P.setv("Collection Report", c.receipt_no == rn, "receipt_mode", None)
    P.add("DCI-02", "Collection Report", rn, "Mandatory field receipt_mode left blank", "receipt_no")

    for lan in P.pick("closed_pre", 1, where=lambda d: d.product_code == "PL"):
        P.append_rows("Loan Master", R["Loan Master"][R["Loan Master"].lan == lan])
        P.add("DCI-03", "Loan Master", lan, "Same LAN appears twice in the Loan Master")
    lm = R["Loan Master"]

    a, b = P.pick("active_old", 2, where=lambda d: d.product_code == "TW")
    asset = lm.loc[lm.lan == a, "asset_id"].iloc[0]
    P.setv("Loan Master", lm.lan == b, "asset_id", asset)
    P.add("DCI-04", "Loan Master", a, f"Asset {asset} financed under two active LANs", touch=[b])
    P.add("DCI-04", "Loan Master", b, f"Asset {asset} financed under two active LANs")

    gap = P.pick("closed_pre", 1)[0]
    P.drop_rows("Loan Master", R["Loan Master"].lan == gap)
    lm = R["Loan Master"]
    P.add("DCI-05", "Loan Master", gap, "LAN missing from the series (deleted from the Loan Master)")

    cm = R["Customer Master"]
    for col, val, what in (("pan", "ABCD1234", "PAN in wrong format"), ("mobile_no", "12345", "10-digit mobile missing"),
                           ("pin_code", "56A001", "PIN code not 6 digits")):
        lan = P.pick("active_old", 1)[0]
        cid = P.cust_of(lan)
        P.setv("Customer Master", cm.customer_id == cid, col, val)
        P.add("DCI-06", "Customer Master", cid, what, "customer_id")

    lan = P.pick("active_old", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "emi_amount", 0.0)
    P.add("DCI-07", "Loan Master", lan, "EMI = 0 on an active loan", touch=[lan])
    P.add("AC-05", "Loan Master", lan, "EMI = 0 does not match PMT (secondary to DCI-07)")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "roi_pct", 45.0)
    P.add(["DCI-07", "AC-06", "AC-05"], "Loan Master", lan, "ROI 45% is above the product cap")

    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "product_code", "XX")
    P.add("DCI-08", "Loan Master", lan, "Product code XX not in the Product Master")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "branch_code", "BR999")
    P.add("DCI-08", "Loan Master", lan, "Branch code BR999 not in the Branch Master")

    # DCI-09: a June disbursement inside the Q-window disbursement report
    p0 = TS(P.cfg.period_start)
    early = lm[(lm.loan_status == "ACTIVE") & (lm.disbursement_date >= p0 - pd.Timedelta(days=40))
               & (lm.disbursement_date < p0)]
    lan = P.pick(early, 1)[0]
    x = lm[lm.lan == lan].copy()
    d = R["Disbursement Report"]
    row = pd.DataFrame([{c_: None for c_ in d.columns}])
    for c_ in d.columns:
        if c_ in x.columns:
            row[c_] = x[c_].values
    row["tranche_no"] = 1
    row["tranche_amount"] = x.disbursed_amount.values
    row["tranche_date"] = x.disbursement_date.values
    row["bank_debit_date"] = x.disbursement_date.values
    row["utr_no"] = "UTRD-OUTOFPERIOD-1"
    row["disbursement_mode"] = "NEFT"
    P.append_rows("Disbursement Report", row.astype(d.dtypes.to_dict(), errors="ignore"))
    P.add("DCI-09", "Disbursement Report", lan, "Disbursement dated before the period included in the period report",
          touch=["UTRD-OUTOFPERIOD-1"])
    # the stray row also has no bank debit and no penny drop
    P.add(["RR-09", "RR-10"], "Disbursement Report", lan, "Out-of-period row has no bank debit / penny drop (secondary)")

    for lan in P.pick("active_old", 1):
        s = R["Repayment Schedule"]
        k = s.index[(s.lan == lan) & (s.instalment_no == 2)][0]
        s.loc[k, "principal_due"] += 1000.0
        s.loc[k, "interest_due"] -= 1000.0
        P.add("DCI-10", "Repayment Schedule", lan, "Scheduled principal no longer sums to disbursed amount")
    for lan in P.pick("active_old", 1):
        s = R["Repayment Schedule"]
        last_i = s.loc[s.lan == lan, "instalment_no"].max()
        P.drop_rows("Repayment Schedule", (s.lan == lan) & (s.instalment_no == last_i))
        P.add("DCI-10", "Repayment Schedule", lan, "Last instalment missing: count differs from tenure")

    lan = P.pick("active_old", 1)[0]
    roi = lm.loc[lm.lan == lan, "roi_pct"].iloc[0]
    P.append_rows("Audit Trail / Change Log", pd.DataFrame([{
        "lan": lan, "field_changed": "ROI", "change_date": TS(P.cfg.period_start) + pd.Timedelta(days=40),
        "old_value": f"{roi + 2:.2f}", "new_value": f"{roi:.2f}", "maker_id": "EMP00003", "checker_id": None}]))
    P.add("DCI-11", "Audit Trail / Change Log", lan, "ROI changed after disbursement with no checker approval")

    lan = P.pick("active_new", 1)[0]
    cid = P.cust_of(lan)
    disb = lm.loc[lm.lan == lan, "disbursement_date"].iloc[0]
    P.setv("Customer Master", cm.customer_id == cid, "kyc_date", disb + pd.Timedelta(days=12))
    P.add("DCI-12", "Customer Master", lan, "KYC completed 12 days after disbursement")
    lan = P.pick("active_old", 1)[0]
    P.setv("Customer Master", cm.customer_id == P.cust_of(lan), "ckyc_no", None)
    P.add("DCI-12", "Customer Master", lan, "CKYC number missing")

    # ---------------- 2. Cross-report completeness
    lan = P.pick("active_new", 1)[0]
    P.remove_from_tape(lan, T)
    P.add(["CR-01", "RR-02"], "EAD", lan, "Loan disbursed in the period is missing from the latest EAD",
          as_on=T, touch=[P.pkey(lan, T)])
    P.add("CR-03", "EAD", lan, "Active loan missing from EAD and not closed (secondary to CR-01)")

    src = P.pick("active_old", 1)[0]
    e = R["EAD"]
    ghost = e[(e.lan == src) & (e.as_on_date == T)].copy()
    ghost["lan"] = "PL0999000001"
    P.append_rows("EAD", ghost)
    P.used_lan.add("PL0999000001")
    P.add("CR-02", "EAD", "PL0999000001", "LAN in EAD with no Loan Master or disbursement record", as_on=T,
          touch=[P.pkey(src, T)])

    lan = P.pick("active_old", 1)[0]
    P.remove_from_tape(lan, T)
    P.add("CR-03", "EAD", lan, "Active loan in Loan Master is not in the latest EAD and not closed", as_on=T,
          touch=[P.pkey(lan, T)])

    clw = R["Closed Loan List"]
    lan = P.pick(lm[lm.lan.isin(clw.loc[clw.closure_date <= Tp, "lan"])], 1)[0]
    e = R["EAD"]
    last_row = e[e.lan == lan].sort_values("as_on_date").tail(1).copy()
    if len(last_row):
        last_row["as_on_date"] = T
        P.append_rows("EAD", last_row)
        P.add("CR-04", "EAD", lan, "Closed loan still shows outstanding in the latest EAD", as_on=T,
              touch=[P.pkey(lan, T)])

    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    P.drop_rows("Interest File", (i.lan == lan) & (i.as_on_date == T))
    P.add("CR-05", "Interest File", lan, "Active loan with outstanding has no interest booked", as_on=T)

    lan = "TW0999000009"
    c = R["Collection Report"]
    r = c.iloc[[0]].copy()
    r["lan"], r["receipt_no"], r["utr_no"] = lan, "RCT-UNKNOWN-1", "UTRC-UNKNOWN-1"
    r["principal_allocated"], r["interest_allocated"], r["charges_allocated"] = 0.0, 0.0, r.receipt_amount.values
    P.append_rows("Collection Report", r)
    P.add("CR-06", "Collection Report", lan, "Collection against a LAN that does not exist", touch=["RCT-UNKNOWN-1"])
    P.add("CL-01", "Collection Report", "RCT-UNKNOWN-1", "Receipt maps to no valid LAN", "receipt_no")

    lan = P.pick("npa_last", 1)[0]
    n = R["NPA Report"]
    P.setv("NPA Report", (n.lan == lan) & (n.as_on_date == T), "npa_flag", False)
    P.add("CR-07", "NPA Report", lan, "DPD above 90 in both reports but not tagged NPA in the NPA Report", as_on=T)

    lan = P.pick("active_old", 1)[0]
    other = P.pick("active_old", 1)[0]
    e = R["EAD"]
    P.setv("EAD", (e.lan == lan) & (e.as_on_date == T), "customer_id", P.cust_of(other))
    P.add(["CR-08", "CR-13"], "EAD", lan, "Customer ID in EAD differs from the Loan Master and the previous tape",
          as_on=T, touch=[P.cust_of(other), P.cust_of(lan)])
    lan = P.pick("active_new", 1)[0]
    d = R["Disbursement Report"]
    P.setv("Disbursement Report", d.lan == lan, "sanction_amount", d.loc[d.lan == lan, "sanction_amount"] + 50_000)
    P.add("CR-08", "Disbursement Report", lan, "Sanction amount differs between Disbursement Report and Loan Master")

    wo = R["Write-off Register"]
    wol = wo[(wo.write_off_date > P.dates[0]) & (wo.write_off_date <= Tp)]
    cand = lm[lm.lan.isin(wol.lan)]
    if len(cand):
        lan = P.pick(cand, 1)[0]
        e = R["EAD"]
        rw = e[e.lan == lan].sort_values("as_on_date").tail(1).copy()
        rw["as_on_date"] = T
        P.append_rows("EAD", rw)
        P.add("CR-09", "EAD", lan, "Written-off loan still carried in the live EAD", as_on=T, touch=[P.pkey(lan, T)])

    asg = R["Assignment Register"]
    lan = P.pick(lm[lm.lan.isin(asg.lan)], 1)[0]
    x = lm[lm.lan == lan].iloc[0]
    e = R["EAD"]
    tmpl = e[e.as_on_date == T].iloc[[0]].copy()
    for c_ in ("customer_id", "product_code", "branch_code", "roi_pct", "disbursement_date", "disbursed_amount"):
        tmpl[c_] = x[c_]
    pos = float(asg.loc[asg.lan == lan, "outstanding_principal"].iloc[0])
    tmpl[["lan", "outstanding_principal", "opening_principal", "accrued_interest", "ead_amount", "dpd", "stage",
          "npa_flag", "asset_class", "provision_amount", "accrued_not_due_interest", "overdue_principal",
          "overdue_interest", "overdue_amount"]] = [lan, pos, pos, 0.0, pos, 0, "STAGE1", False, "STD",
                                                    round(pos * M.weighted_pd(x.product_code, 1) * M.LGD[x.product_code] / 10000, 2),
                                                    0.0, 0.0, 0.0, 0.0]
    P.append_rows("EAD", tmpl)
    P.add("CR-10", "EAD", lan, "Loan sold under direct assignment still carried at 100% on book", as_on=T,
          touch=[P.pkey(lan, T)])

    lan = P.pick("npa_last", 1)[0]
    cic = R["CIC Submission File"]
    m = (cic.lan == lan) & (cic.as_on_date == T)
    P.setv("CIC Submission File", m, "reported_dpd", 0)
    P.setv("CIC Submission File", m, "reported_asset_class", "STD")
    P.add("CR-11", "CIC Submission File", lan, "NPA loan reported to the bureau as standard with DPD 0", as_on=T)

    lan = P.pick("active_old", 1)[0]
    mid = P.dates[-2]
    P.remove_from_tape(lan, mid)
    P.add("CR-12", "EAD", lan, "LAN drops out of the previous tape and reappears in the latest", as_on=mid,
          touch=[P.pkey(lan, mid)])

    lan = P.pick("active_old", 1)[0]
    e = R["EAD"]
    P.setv("EAD", (e.lan == lan) & (e.as_on_date == T), "disbursed_amount",
           e.loc[(e.lan == lan) & (e.as_on_date == T), "disbursed_amount"] + 25_000)
    P.add(["CR-13", "CR-08"], "EAD", lan, "Disbursed amount changed between tapes with no change-log entry", as_on=T)

    # ---------------- 3. Date logic
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "sanction_date", lm.loc[lm.lan == lan, "disbursement_date"] + pd.Timedelta(days=5))
    P.add("DL-01", "Loan Master", lan, "Disbursed 5 days before sanction")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "application_date", lm.loc[lm.lan == lan, "sanction_date"] + pd.Timedelta(days=3))
    P.add("DL-02", "Loan Master", lan, "Sanctioned before the application date")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "first_emi_date", lm.loc[lm.lan == lan, "disbursement_date"])
    P.add(["DL-03", "DL-05", "AC-07"], "Loan Master", lan, "First EMI on the disbursement date")
    lan = P.pick("active_new", 1, where=lambda d: d.sanction_date < d.disbursement_date)[0]
    P.setv("Loan Master", lm.lan == lan, "interest_start_date", lm.loc[lm.lan == lan, "sanction_date"])
    P.add(["DL-04", "II-02"], "Loan Master", lan, "Interest charged from sanction date, before the money was paid out")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "maturity_date",
           lm.loc[lm.lan == lan, "maturity_date"].map(lambda v: TS(add_months(v.date(), 2))))
    P.add(["DL-05", "AC-07"], "Loan Master", lan, "Maturity date two months later than first EMI + tenure")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "sanction_date", TS(1999, 3, 1))
    P.setv("Loan Master", lm.lan == lan, "application_date", TS(1999, 2, 20))
    P.add("DL-06", "Loan Master", lan, "Sanction dated 1999, before the product launch")
    lan = P.pick("active_old", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "closure_date", TS(P.cfg.period_end) - pd.Timedelta(days=20))
    P.add("DL-07", "Loan Master", lan, "Active loan carries a closure date")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "closure_date", pd.NaT)
    P.add("DL-07", "Loan Master", lan, "Closed loan with blank closure date")
    lan = P.pick("active_old", 1)[0]
    s = R["Repayment Schedule"]
    k = s.index[(s.lan == lan) & (s.instalment_no == 3)][0]
    s.loc[k, "due_date"] = s.loc[k, "due_date"] + pd.Timedelta(days=7)
    P.add("DL-08", "Repayment Schedule", lan, "EMI due day changes for one instalment with no recorded reason")
    lan = P.pick("active_new", 1)[0]
    c = R["Collection Report"]
    r = c.iloc[[0]].copy()
    disb = lm.loc[lm.lan == lan, "disbursement_date"].iloc[0]
    r[["lan", "receipt_no", "utr_no", "receipt_date", "receipt_amount", "principal_allocated", "interest_allocated",
       "charges_allocated", "receipt_mode", "customer_id", "clearing_date", "dpd", "bounce_count"]] = [
        lan, "RCT-PREDISB-1", "UTRC-PREDISB-1", disb - pd.Timedelta(days=10), 5000.0, 0.0, 0.0, 5000.0, "UPI",
        P.cust_of(lan), disb - pd.Timedelta(days=10), 0, 0]
    P.append_rows("Collection Report", r)
    P.add("DL-09", "Collection Report", lan, "Receipt dated 10 days before disbursement", touch=["RCT-PREDISB-1"])

    n = R["NPA Report"]
    nt = n[(n.as_on_date == T) & n.npa_flag.astype(bool)]
    cont = nt[(nt.dpd == (nt.as_on_date - nt.npa_date).dt.days + 91) & (nt.npa_date + pd.Timedelta(days=40) < Tp)]
    lan = P.pick(lm[lm.lan.isin(cont.lan)], 1)[0]
    P.setv("NPA Report", n.lan == lan, "npa_date", n.loc[n.lan == lan, "npa_date"] + pd.Timedelta(days=40))
    P.add("DL-10", "NPA Report", lan, "NPA tagged 40 days late: DPD on the NPA date was 131, not 91")

    wo = R["Write-off Register"]
    wl = wo[wo.npa_date.notna()]
    lan = P.pick(lm[lm.lan.isin(wl.lan)], 1)
    if lan:
        lan = lan[0]
        P.setv("Write-off Register", wo.lan == lan, "npa_date", wo.loc[wo.lan == lan, "write_off_date"] + pd.Timedelta(days=15))
        P.add("DL-11", "Write-off Register", lan, "Write-off dated before the NPA date")

    lan = P.pick("active_old", 1)[0]
    disb = lm.loc[lm.lan == lan, "disbursement_date"].iloc[0]
    P.setv("Customer Master", R["Customer Master"].customer_id == P.cust_of(lan), "birth_date",
           disb - pd.Timedelta(days=int(16 * 365.25)))
    P.add("DL-12", "Customer Master", lan, "Borrower was 16 at disbursement")

    lan = P.pick("active_new", 1)[0]
    d = R["Disbursement Report"]
    dd = d.loc[d.lan == lan, "disbursement_date"].iloc[0]
    sunday = dd + pd.Timedelta(days=(6 - dd.weekday()) % 7 or 7)
    if sunday.month != dd.month:
        sunday = dd - pd.Timedelta(days=dd.weekday() + 1)
    m = d.lan == lan
    utr = d.loc[m, "utr_no"].iloc[0]
    for col in ("disbursement_date", "bank_debit_date", "booking_date", "tranche_date"):
        P.setv("Disbursement Report", m, col, sunday)
    b = R["Bank Statement"]
    P.setv("Bank Statement", b.utr_no == utr, "txn_date", sunday)
    P.setv("Bank Statement", b.utr_no == utr, "value_date", sunday)
    P.add("DL-13", "Disbursement Report", lan, "Disbursement and bank debit dated on a Sunday", touch=[utr])

    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "maturity_date", lm.loc[lm.lan == lan, "disbursement_date"] - pd.Timedelta(days=1))
    P.add(["DL-14", "DL-05", "AC-07"], "Loan Master", lan, "Maturity date before the disbursement date")

    n = R["NPA Report"]
    both = set(n.loc[(n.as_on_date == T) & n.npa_flag.astype(bool), "lan"]) & \
        set(n.loc[(n.as_on_date == Tp) & n.npa_flag.astype(bool), "lan"])
    lan = P.pick(lm[lm.lan.isin(both)], 1)[0]
    m = (n.lan == lan) & (n.as_on_date == T)
    P.setv("NPA Report", m, "npa_date", n.loc[m, "npa_date"] + pd.Timedelta(days=15))
    P.add("DL-18", "NPA Report", lan, "NPA date moved by 15 days in the latest tape with no upgrade", as_on=T)

    # ---------------- 4. Amount & terms
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "sanction_amount", (lm.loc[lm.lan == lan, "sanction_amount"] * 0.9).round(-2))
    P.add("AC-01", "Loan Master", lan, "Disbursed above sanction")
    lan = P.pick("closed_pre", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "net_disbursed_amount", lm.loc[lm.lan == lan, "net_disbursed_amount"] - 2500)
    P.add("AC-01", "Loan Master", lan, "Net disbursal short by Rs 2,500 with no deduction to explain it")

    lan = P.pick("active_new", 1)[0]
    d = R["Disbursement Report"]
    r = d[d.lan == lan].copy()
    r["tranche_no"], r["tranche_amount"], r["utr_no"] = 2, (r.sanction_amount * 0.25).round(2), "UTRD-TRANCHE2-1"
    P.append_rows("Disbursement Report", r)
    P.add("AC-02", "Disbursement Report", lan, "Second tranche takes cumulative disbursal above sanction",
          touch=["UTRD-TRANCHE2-1"])
    P.add("RR-09", "Disbursement Report", lan, "Second tranche has no bank debit (secondary)")

    lan = P.pick("active_new", 1)[0]
    e = R["EAD"]
    first = e[e.lan == lan].as_on_date.min()
    m = (e.lan == lan) & (e.as_on_date == first)
    P.setv("EAD", m, "outstanding_principal", e.loc[m, "outstanding_principal"] + e.loc[m, "disbursed_amount"] * 0.08)
    P.add(["AC-03", "AC-09", "RR-04"], "EAD", lan, "Carrying amount at disbursement 8% above the principal paid out",
          as_on=first, touch=[P.pkey(lan, first)])
    P.add("RR-01", "EAD", lan, "Principal roll-forward breaks (secondary)")

    lan = P.pick("active_old", 1, where=lambda d: d.product_code == "TW")[0]
    P.setv("Loan Master", lm.lan == lan, "asset_cost", (lm.loc[lm.lan == lan, "sanction_amount"] / 1.10).round(-2))
    P.add("AC-04", "Loan Master", lan, "LTV 110%: loan larger than the asset cost")

    lan = P.pick("active_old", 1)[0]
    P.setv("Loan Master", lm.lan == lan, "emi_amount", lm.loc[lm.lan == lan, "emi_amount"] + 250)
    P.add("AC-05", "Loan Master", lan, "EMI Rs 250 higher than PMT(ROI/12, tenure, principal)")

    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    P.setv("Interest File", (i.lan == lan) & (i.as_on_date == T), "roi_pct",
           i.loc[(i.lan == lan) & (i.as_on_date == T), "roi_pct"] + 1.0)
    P.add("AC-06", "Interest File", lan, "ROI in the Interest File 1% above the Loan Master", as_on=T)

    lan = P.pick("closed_pre", 1)[0]
    fee = lm.loc[lm.lan == lan, "processing_fee"].iloc[0]
    P.setv("Loan Master", lm.lan == lan, "processing_fee", fee * 2.5)
    P.setv("Loan Master", lm.lan == lan, "net_disbursed_amount", lm.loc[lm.lan == lan, "net_disbursed_amount"] - fee * 1.5)
    P.add("AC-08", "Loan Master", lan, "Processing fee 2.5x the product rate")

    lan = P.pick("active_old", 1, where=lambda d: d.sanction_amount > 600_000)[0]
    P.setv("Loan Master", lm.lan == lan, "approval_level", "L1")
    P.add(["AC-11", "IP-02"], "Loan Master", lan, "Sanctioned by an L1 officer above the L1 limit")

    rr = R["Rate Reset Log"]
    if len(rr):
        lan = P.pick(lm[lm.lan.isin(rr.lan)], 1)[0]
        m = (rr.lan == lan) & (rr.reset_date == rr.loc[rr.lan == lan, "reset_date"].max())
        P.setv("Rate Reset Log", m, "roi_after_pct", rr.loc[m, "roi_after_pct"] + 0.75)
        P.add("AC-12", "Rate Reset Log", lan, "New ROI 0.75% above benchmark + spread")

    k = R["KFS"]
    lan = P.pick(lm[lm.lan.isin(k.lan) & lm.lan.isin(P.pools["active_new"].lan)], 1)[0]
    P.setv("KFS", k.lan == lan, "kfs_apr_pct", k.loc[k.lan == lan, "kfs_apr_pct"] - 1.5)
    P.add("AC-13", "KFS", lan, "APR in the KFS 1.5% below the XIRR on actual cash flows")

    ei = R["EIR Schedule"]
    lan = P.pick(lm[lm.lan.isin(ei.lan) & lm.lan.isin(P.pools["active_old"].lan)], 1)[0]
    P.setv("EIR Schedule", ei.lan == lan, "eir_pct", 45.0)
    P.add(["AC-14", "EI-01"], "EIR Schedule", lan, "EIR 45%, far outside the product range")

    lan = P.pick("active_old", 1, where=lambda d: d.product_code.isin(["HL", "LAP"]))
    if lan:
        P.setv("Loan Master", lm.lan == lan[0], "asset_id", None)
        P.setv("Loan Master", lm.lan == lan[0], "asset_cost", np.nan)
        P.add("AC-15", "Loan Master", lan[0], "Secured mortgage loan with no collateral ID or value")

    # ---------------- 5. Roll-forward & reconciliation
    lan = P.pick("active_old", 1)[0]
    e = R["EAD"]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "outstanding_principal", e.loc[m, "outstanding_principal"] - 10_000)
    P.add(["RR-01", "RR-03"], "EAD", lan, "Outstanding fell Rs 10,000 more than principal collected", as_on=T,
          touch=[P.pkey(lan, T)])
    tb = R["GL/TB"]
    m = (tb.gl_code == "110100") & (tb.product_code == "PL") & (tb.as_on_date == T)
    P.setv("GL/TB", m, "gl_balance", tb.loc[m, "gl_balance"] + 100_000)
    P.add("RR-05", "GL/TB", f"PL|{T.date()}", "Loan principal GL for PL is Rs 1 lakh above the EAD", "product|date", T)
    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    m = (i.lan == lan) & (i.as_on_date == T)
    P.setv("Interest File", m, "interest_collected", i.loc[m, "interest_collected"] + 777)
    P.add("RR-06", "Interest File", lan, "Interest receivable roll-forward breaks by Rs 777", as_on=T)
    lan = P.pick("active_old", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "accrued_not_due_interest", e.loc[m, "accrued_not_due_interest"] * 3 + 500)
    P.add("RR-07", "EAD", lan, "Accrued-not-due interest about 3x the recomputed amount", as_on=T)
    tb = R["GL/TB"]
    m = (tb.gl_code == "410100") & (tb.product_code == "TW") & (tb.as_on_date == T)
    P.setv("GL/TB", m, "credit_total", tb.loc[m, "credit_total"] + 50_000)
    P.add("RR-08", "GL/TB", f"TW|{T.date()}", "Interest income in GL Rs 50,000 above the Interest File", "product|date", T)
    lan = P.pick("active_new", 1)[0]
    d, b = R["Disbursement Report"], R["Bank Statement"]
    utr = d.loc[d.lan == lan, "utr_no"].iloc[0]
    P.setv("Bank Statement", b.utr_no == utr, "debit_amount", b.loc[b.utr_no == utr, "debit_amount"] - 1000)
    P.add("RR-09", "Bank Statement", lan, "Bank debit Rs 1,000 less than the disbursement", touch=[utr])
    P.append_rows("Bank Statement", pd.DataFrame([{
        "bank_account_no": b.bank_account_no.iloc[0], "txn_date": TS(P.cfg.period_end) - pd.Timedelta(days=9),
        "utr_no": "UTRD-NOLAN-1", "debit_amount": 185_000.0, "credit_amount": 0.0,
        "narration": "NEFT/UTRD-NOLAN-1/UNKNOWN BENEFICIARY", "value_date": TS(P.cfg.period_end) - pd.Timedelta(days=9),
        "lan": None}]))
    P.add("RR-09", "Bank Statement", "UTRD-NOLAN-1", "Disbursement-account debit with no LAN", "utr_no")
    lan = P.pick("active_new", 1)[0]
    pdr = R["Penny-check Report"]
    P.setv("Penny-check Report", pdr.lan == lan, "penny_drop_status", "FAILED")
    P.add("RR-10", "Penny-check Report", lan, "Penny-drop failed but the loan was disbursed")
    c, b = R["Collection Report"], R["Bank Statement"]
    lan = P.pick(P.pools["active_old"], 1, where=lambda d: d.lan.isin(c.loc[c.utr_no.notna(), "lan"]))[0]
    nc = c[(c.lan == lan) & c.utr_no.notna()]
    if len(nc):
        utr = nc.utr_no.iloc[-1]
        P.drop_rows("Bank Statement", b.utr_no == utr)
        P.add("RR-11", "Bank Statement", lan, "Receipt recorded in the system has no bank credit", touch=[utr])
    ins = R["Insurer / Dealer Statements"]
    lan = P.pick(lm[lm.lan.isin(ins.loc[ins.insurance_amount > 0, "lan"])], 1)[0]
    P.setv("Insurer / Dealer Statements", ins.lan == lan, "insurance_remitted_amount", 0.0)
    P.add("RR-12", "Insurer / Dealer Statements", lan, "Insurance premium collected but never remitted")
    lan = P.pick("active_old", 1)[0]
    e = R["EAD"]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "ead_amount", e.loc[m, "ead_amount"] + 20_000)
    P.add("RR-13", "EAD", lan, "EAD rose Rs 20,000 while principal outstanding fell", as_on=T)
    # months on book and covered / uncovered split (extension columns, not in A25)
    lan = P.pick("active_old", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "mob", e.loc[m, "mob"] + 3)
    P.add(["DL-16", "DL-17"], "EAD", lan, "MOB on the latest tape is 3 months ahead of the disbursal date",
          as_on=T)
    lan = P.pick("active_old", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "covered_amount", e.loc[m, "covered_amount"] + 25_000)
    P.add("AC-16", "EAD", lan, "Covered plus uncovered exposure exceeds GBV by Rs 25,000", as_on=T)
    wo = R["Write-off Register"]
    win = wo[wo.write_off_date > P.dates[0]]
    lan = P.pick(lm[lm.lan.isin(win.lan)], 1)
    if lan:
        e = R["EAD"]
        wdt = wo.loc[wo.lan == lan[0], "write_off_date"].iloc[0]
        prev_pos = e[(e.lan == lan[0]) & (e.as_on_date < wdt)].sort_values("as_on_date").outstanding_principal.iloc[-1]
        P.setv("Write-off Register", wo.lan == lan[0], "write_off_amount", round(prev_pos * 1.3, 2))
        P.add("RR-14", "Write-off Register", lan[0], "Write-off 30% above the previous tape's principal outstanding")

    # ---------------- 6. Interest income
    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    m = (i.lan == lan) & (i.as_on_date == T)
    P.setv("Interest File", m, "interest_income", i.loc[m, "interest_income"] * 3)
    P.add("II-01", "Interest File", lan, "Interest booked at 3x the recomputed amount", as_on=T)
    P.add("RR-06", "Interest File", lan, "Receivable roll-forward breaks (secondary to II-01)")
    clw = R["Closed Loan List"]
    lan = P.pick(lm[lm.lan.isin(clw.loc[clw.closure_date <= Tp, "lan"])], 1)[0]
    rw = R["Interest File"][R["Interest File"].lan != lan].iloc[[0]].copy()
    rw["lan"], rw["as_on_date"], rw["interest_income"] = lan, T, 1234.0
    P.append_rows("Interest File", rw)
    P.add("II-03", "Interest File", lan, "Interest accrued after the closure date", as_on=T)
    P.add("CR-05", "Interest File", lan, "Interest File LAN not in EAD (secondary to II-03)")
    fc = clw[clw.closure_type == "FORECLOSURE"]
    lan = P.pick(lm[lm.lan.isin(fc.lan)], 1)
    if lan:
        P.setv("Closed Loan List", clw.lan == lan[0], "foreclosure_charge_amount",
               clw.loc[clw.lan == lan[0], "foreclosure_charge_amount"] + 5000)
        P.add(["II-04", "CL-08"], "Closed Loan List", lan[0], "Foreclosure charge Rs 5,000 above policy")
    rp = R["Repossession Register"]
    lan = P.pick(lm[lm.lan.isin(rp.lan)], 1)
    if lan:
        P.setv("Repossession Register", rp.lan == lan[0], "interest_income", 15_000.0)
        P.add("II-05", "Repossession Register", lan[0], "Interest recognised after repossession")
    lan = P.pick("active_old", 1)[0]
    m = (i.lan == lan) & (i.as_on_date == T)
    i = R["Interest File"]
    m = (i.lan == lan) & (i.as_on_date == T)
    P.setv("Interest File", m, "interest_income", 0.0)
    P.setv("Interest File", m, "interest_accrued", 0.0)
    P.add("II-07", "Interest File", lan, "Performing loan with zero interest for the month", as_on=T)
    P.add("RR-06", "Interest File", lan, "Receivable roll-forward breaks (secondary to II-07)")
    lan = P.pick("active_old", 1)[0]
    c = R["Collection Report"]
    rn = c.loc[c.lan == lan, "receipt_no"]
    if len(rn):
        P.setv("Collection Report", c.receipt_no == rn.iloc[-1], "advance_receipt_amount",
               c.loc[c.receipt_no == rn.iloc[-1], "receipt_amount"] * 2)
        P.add("II-08", "Collection Report", lan, "Two EMIs paid in advance with no interest reversal")
    c = R["Collection Report"]
    withc = c[(c.charges_allocated > 0) & (c.principal_allocated > c.charges_allocated)]
    lan = P.pick(lm[lm.lan.isin(withc.lan) & lm.lan.isin(P.pools["active_old"].lan)], 1)
    if lan:
        rn = withc.loc[withc.lan == lan[0], "receipt_no"].iloc[-1]
        m = c.receipt_no == rn
        P.setv("Collection Report", m, "principal_allocated", c.loc[m, "principal_allocated"] + c.loc[m, "charges_allocated"])
        P.setv("Collection Report", m, "charges_allocated", 0.0)
        P.add("II-09", "Collection Report", lan[0], "Receipt applied to principal before overdue charges",
              touch=[rn, P.pkey(lan[0], T)])
        P.add("RR-01", "Collection Report", lan[0], "Principal collected no longer ties to the EAD (secondary)")
    lan = P.pick("closed_pre", 1, where=lambda d: d.subvention_amount > 0)
    if lan:
        amt = lm.loc[lm.lan == lan[0], "subvention_amount"].iloc[0]
        P.setv("Loan Master", lm.lan == lan[0], "subvention_amount", amt * 2)
        P.setv("Loan Master", lm.lan == lan[0], "net_disbursed_amount", lm.loc[lm.lan == lan[0], "net_disbursed_amount"] - amt)
        P.add("II-11", "Loan Master", lan[0], "Subvention twice scheme % x loan amount")
    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    P.setv("Interest File", (i.lan == lan) & (i.as_on_date == T), "penal_charge_amount", 750.0)
    P.add("II-13", "Interest File", lan, "Penal charge Rs 750 booked in the interest file (capitalised)", as_on=T)
    c = R["Collection Report"]
    b2 = c[c.bounce_count >= 1]
    lan = P.pick(lm[lm.lan.isin(b2.lan) & lm.lan.isin(P.pools["active_old"].lan)], 1)
    if lan:
        rn = b2.loc[b2.lan == lan[0], "receipt_no"].iloc[-1]
        m = c.receipt_no == rn
        P.setv("Collection Report", m, "charges_allocated", c.loc[m, "charges_allocated"] + 700)
        P.setv("Collection Report", m, "receipt_amount", c.loc[m, "receipt_amount"] + 700)
        P.add("II-14", "Collection Report", lan[0], "Bounce charge Rs 700 above bounces x Rs 500", touch=[rn])
    lan = P.pick("active_old", 1)[0]
    i = R["Interest File"]
    P.setv("Interest File", (i.lan == lan) & (i.as_on_date == T), "roi_pct", 0.0)
    P.add(["II-15", "AC-06"], "Interest File", lan, "Interest accrued while ROI is 0", as_on=T)

    # ---------------- 7. NPA & staging
    e = R["EAD"]
    last = e[e.as_on_date == T]
    prev = e[e.as_on_date == Tp].set_index("lan")
    c = R["Collection Report"]
    paid_last = set(c[(c.receipt_date > Tp) & (c.receipt_date <= T)].lan)
    s2 = last[(last.stage == "STAGE2") & last.lan.isin(prev.index) & ~last.lan.isin(paid_last)]
    s2 = s2[s2.lan.map(prev.dpd) >= 31]
    lan = P.pick(lm[lm.lan.isin(s2.lan)], 1)
    if lan:
        m = (e.lan == lan[0]) & (e.as_on_date == T)
        P.setv("EAD", m, "dpd", 0)
        P.setv("EAD", m, "stage", "STAGE1")
        p = lm.loc[lm.lan == lan[0], "product_code"].iloc[0]
        P.setv("EAD", m, "provision_amount", (e.loc[m, "ead_amount"] * M.weighted_pd(p, 1) * M.LGD[p] / 10000).round(2))
        P.add(["NP-01", "NP-21"], "EAD", lan[0], "System DPD reset to 0 with no receipt: overdue instalments unpaid",
              as_on=T, touch=[P.pkey(lan[0], T)])
    st2 = last[(last.stage == "STAGE2") & last.lan.isin(prev.index)]
    # NP-22 needs a falling provision rate with rising DPD: Stage 2 on both tapes, DPD up
    st2 = st2[(st2.lan.map(prev.stage) == "STAGE2").values & (st2.dpd.values > st2.lan.map(prev.dpd).values)]
    lan = P.pick(lm[lm.lan.isin(st2.lan)], 1)
    if lan:
        m = (e.lan == lan[0]) & (e.as_on_date == T)
        P.setv("EAD", m, "stage", "STAGE1")
        p = lm.loc[lm.lan == lan[0], "product_code"].iloc[0]
        P.setv("EAD", m, "provision_amount", (e.loc[m, "ead_amount"] * M.weighted_pd(p, 1) * M.LGD[p] / 10000).round(2))
        P.add(["NP-02", "NP-22"], "EAD", lan[0], "DPD 31-90 but tagged Stage 1, provision on Stage 1 rate", as_on=T,
              touch=[P.pkey(lan[0], T)])
    n = R["NPA Report"]
    lan = P.pick(lm[lm.lan.isin(n.loc[(n.as_on_date == T) & n.npa_flag.astype(bool) & (n.dpd > 120), "lan"])], 1)
    if lan:
        m = (n.lan == lan[0]) & (n.as_on_date == T)
        P.setv("NPA Report", m, "upgrade_date", T - pd.Timedelta(days=5))
        P.add("NP-03", "NPA Report", lan[0], "Upgrade date recorded while arrears remain unpaid", as_on=T)

    # NP-05 / NP-14: give an NPA borrower a second, standard loan
    npa_l = P.pick("npa_last", 1)
    std_l = P.pick("active_old", 1)
    if npa_l and std_l:
        cid = P.cust_of(npa_l[0])
        old = P.cust_of(std_l[0])
        for rep in ("Loan Master", "EAD", "NPA Report", "Collection Report", "Closed Loan List", "Application Data"):
            df = R[rep]
            if "customer_id" in df.columns:
                P.setv(rep, df.lan == std_l[0], "customer_id", cid)
        P.add(["NP-05", "NP-14"], "EAD", std_l[0], f"Borrower {cid} has an NPA loan but this loan is standard",
              touch=[cid, old, npa_l[0]])
        lm = R["Loan Master"]

    lan = P.pick("npa_last", 1)[0]
    i = R["Interest File"]
    m = (i.lan == lan) & (i.as_on_date == T)
    P.setv("Interest File", m, "interest_income", 4321.0)
    P.add("NP-06", "Interest File", lan, "Interest accrued on an NPA loan without receipt", as_on=T)
    P.add("RR-06", "Interest File", lan, "Receivable roll-forward breaks (secondary to NP-06)")

    wo = R["Write-off Register"]
    lan = P.pick(lm[lm.lan.isin(wo.lan)], 1)
    if lan:
        P.setv("Write-off Register", wo.lan == lan[0], "approval_ref", None)
        P.add("NP-08", "Write-off Register", lan[0], "Write-off with no approval reference")

    lan = P.pick("active_old", 1)[0]
    m = lm.lan == lan
    P.setv("Loan Master", m, "restructure_flag", True)
    P.setv("Loan Master", m, "restructure_date", TS(P.cfg.period_start) + pd.Timedelta(days=20))
    P.setv("Loan Master", m, "original_tenure_months", lm.loc[m, "tenure_months"] - 12)
    P.setv("Loan Master", m, "original_emi_amount", (lm.loc[m, "emi_amount"] * 1.25).round(2))
    e = R["EAD"]
    P.setv("EAD", (e.lan == lan) & (e.as_on_date >= TS(P.cfg.period_start) + pd.Timedelta(days=20)), "restructure_flag", True)
    P.add(["NP-09", "EC-05"], "Loan Master", lan, "Restructured loan still in Stage 1 with no SICR assessment")

    od = last[(last.dpd > 30) & ~last.npa_flag.astype(bool)]
    od_l = P.pick(lm[lm.lan.isin(od.lan)], 1)
    new_l = P.pick("active_new", 1)
    if od_l and new_l:
        cid = P.cust_of(od_l[0])
        P.touched.add(P.cust_of(new_l[0]))
        for rep in ("Loan Master", "EAD", "NPA Report", "Collection Report", "Disbursement Report", "Application Data"):
            df = R[rep]
            if "customer_id" in df.columns:
                P.setv(rep, df.lan == new_l[0], "customer_id", cid)
        P.add("NP-10", "Loan Master", new_l[0], f"Fresh loan to borrower {cid} while an existing loan is 30+ DPD",
              touch=[cid, od_l[0]])
        lm = R["Loan Master"]

    e = R["EAD"]
    for ref, fn, desc in (
        ("NP-12", lambda v, ead: (v * 0.5).round(2), "Provision half the ECL model rate"),
        ("NP-18", lambda v, ead: (ead * 1.4).round(2), "Provision 140% of EAD"),
    ):
        lan = P.pick("active_old", 1)[0]
        m = (e.lan == lan) & (e.as_on_date == T)
        P.setv("EAD", m, "provision_amount", fn(e.loc[m, "provision_amount"], e.loc[m, "ead_amount"]))
        P.add([ref, "EC-01"] if ref == "NP-12" else [ref, "NP-12"], "EAD", lan, desc, as_on=T, touch=[P.pkey(lan, T)])
    lan = P.pick("npa_last", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "provision_amount", 0.0)
    P.add(["NP-19", "NP-12"], "EAD", lan, "Stage 3 loan with zero provision", as_on=T, touch=[P.pkey(lan, T)])
    lan = P.pick("npa_last", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "stage", "STAGE2")
    p = lm.loc[lm.lan == lan, "product_code"].iloc[0]
    P.setv("EAD", m, "provision_amount", (e.loc[m, "ead_amount"] * M.weighted_pd(p, 2) * M.LGD[p] / 10000).round(2))
    P.add(["NP-17", "NP-02"], "EAD", lan, "NPA flag still set while stage shows Stage 2", as_on=T,
          touch=[P.pkey(lan, T)])

    n3 = last[last.npa_flag.astype(bool) & (last.dpd > 120) & last.lan.isin(prev.index)]
    lan = P.pick(lm[lm.lan.isin(n3.lan)], 1)
    if lan:
        m = (e.lan == lan[0]) & (e.as_on_date == T)
        P.setv("EAD", m, "dpd", e.loc[m, "dpd"] + 60)
        P.add("NP-20", "EAD", lan[0], "DPD rose 91 days in a 31-day month", as_on=T)
    up = last[last.lan.isin(prev.index)]
    up = up[(up.dpd.values > up.lan.map(prev.dpd).values) & (up.stage == "STAGE2")]
    lan = P.pick(lm[lm.lan.isin(up.lan)], 1)
    if lan:
        m = (e.lan == lan[0]) & (e.as_on_date == T)
        P.setv("EAD", m, "provision_amount", (prev.loc[lan[0], "provision_amount"] * 0.5).round(2))
        P.add(["NP-22", "NP-12"], "EAD", lan[0], "Provision halved while DPD rose", as_on=T, touch=[P.pkey(lan[0], T)])
    lan = P.pick("active_old", 1)[0]
    m = (e.lan == lan) & (e.as_on_date == T)
    if lan in prev.index:
        P.setv("EAD", m, "provision_amount", prev.loc[lan, "provision_amount"])
        P.add(["NP-23", "NP-12"], "EAD", lan, "Provision identical to last month although EAD changed", as_on=T,
              touch=[P.pkey(lan, T)])

    # ---------------- 8. Collections & closure
    lan = P.pick("active_old", 1)[0]
    c = R["Collection Report"]
    rn = c.loc[c.lan == lan, "receipt_no"].iloc[-1]
    P.setv("Collection Report", c.receipt_no == rn, "suspense_amount", c.loc[c.receipt_no == rn, "receipt_amount"])
    P.add("CL-01", "Collection Report", rn, "Receipt parked in suspense, not applied to the loan", "receipt_no")
    lan = P.pick("active_old", 1)[0]
    rr_ = c[c.lan == lan].iloc[[-1]].copy()
    orig = rr_.receipt_no.iloc[0]
    rr_["receipt_no"] = "RCT-DUP-1"
    P.append_rows("Collection Report", rr_)
    P.add("CL-02", "Collection Report", "RCT-DUP-1", "Same LAN, date, amount and UTR as another receipt", "receipt_no",
          touch=[lan, P.pkey(lan, T)])
    P.add("CL-02", "Collection Report", orig, "Original of the duplicated receipt", "receipt_no")
    lan = P.pick("active_old", 1)[0]
    c = R["Collection Report"]
    base = c[c.lan == lan].iloc[[-1]].copy()
    cid = P.cust_of(lan)
    dt = TS(P.cfg.period_end) - pd.Timedelta(days=12)
    rows = []
    for j in range(2):
        r = base.copy()
        r[["receipt_no", "utr_no", "receipt_date", "clearing_date", "receipt_mode", "receipt_amount",
           "principal_allocated", "interest_allocated", "charges_allocated", "customer_id"]] = [
            f"RCT-CASH-{j + 1}", None, dt, dt, "CASH", 120_000.0, 0.0, 0.0, 120_000.0, cid]
        rows.append(r)
    P.append_rows("Collection Report", pd.concat(rows))
    P.add("CL-03", "Collection Report", cid, "Rs 2.4 lakh cash from one customer in a day (Sec 269ST)", "customer_id",
          touch=["RCT-CASH-1", "RCT-CASH-2", lan])
    c = R["Collection Report"]
    lan = P.pick("active_old", 1)[0]
    rn = c.loc[c.lan == lan, "receipt_no"].iloc[-1]
    P.setv("Collection Report", c.receipt_no == rn, "receipt_status", "BOUNCED")
    P.add("CL-04", "Collection Report", lan, "Bounced receipt never reversed: DPD and balance not updated")
    clw = R["Closed Loan List"]
    for ref, col, desc in (("CL-05", "outstanding_at_closure", "Closed with Rs 5,000 unpaid and no waiver"),):
        lan = P.pick("closed_win", 1, where=lambda d: d.lan.isin(clw.loc[clw.closure_type == "NORMAL", "lan"]))[0]
        P.setv("Closed Loan List", clw.lan == lan, col, clw.loc[clw.lan == lan, col] + 5000)
        P.add(ref, "Closed Loan List", lan, desc)
    lan = P.pick("closed_win", 1)[0]
    P.setv("Closed Loan List", clw.lan == lan, "noc_date", clw.loc[clw.lan == lan, "closure_date"] - pd.Timedelta(days=4))
    P.add("CL-06", "Closed Loan List", lan, "NOC issued 4 days before full settlement")
    lan = P.pick("closed_win", 1)[0]
    P.setv("Closed Loan List", clw.lan == lan, "doc_release_date", clw.loc[clw.lan == lan, "closure_date"] + pd.Timedelta(days=45))
    P.add("CL-06", "Closed Loan List", lan, "Original documents released 45 days after closure")
    st = clw[clw.closure_type == "SETTLEMENT"]
    lan = P.pick(lm[lm.lan.isin(st.lan)], 1)
    if lan:
        P.setv("Closed Loan List", clw.lan == lan[0], "approval_ref", None)
        P.add(["CL-07", "RE-03"], "Closed Loan List", lan[0], "One-time settlement waiver with no approval reference")
    lan = P.pick("active_old", 1)[0]
    e = R["EAD"]
    m = (e.lan == lan) & (e.as_on_date == T)
    P.setv("EAD", m, "outstanding_principal", -1500.0)
    P.add(["CL-10", "CR-04"], "EAD", lan, "Credit balance of Rs 1,500 (over-collection)", as_on=T,
          touch=[P.pkey(lan, T)])
    P.add("RR-01", "EAD", lan, "Principal roll-forward breaks (secondary to CL-10)")

    # ---------------- 9. Disbursement & borrower red flags
    lan = P.pick("active_new", 1, where=lambda d: d.dealer_code == "DIRECT")
    if lan:
        d = R["Disbursement Report"]
        m = d.lan == lan[0]
        P.setv("Disbursement Report", m, "beneficiary_name", "Shree Traders")
        P.setv("Disbursement Report", m, "bank_account_no", "77700011122233")
        P.add(["BR-01", "FN-03"], "Disbursement Report", lan[0], "Paid to a third party not the borrower or dealer")
        P.add("RR-10", "Disbursement Report", lan[0], "Penny-drop account differs from disbursement account (secondary)")
    ring = P.pick("active_old", 4)
    cm = R["Customer Master"]
    if ring:
        mob, acct = "9898989898", "60000000000123"
        for lan in ring:
            cid = P.cust_of(lan)
            P.setv("Customer Master", cm.customer_id == cid, "mobile_no", mob)
            P.setv("Customer Master", cm.customer_id == cid, "bank_account_no", acct)
            P.add(["BR-02", "FN-01", "NP-16"], "Customer Master", cid,
                  "Four unrelated borrowers share one mobile number and bank account", "customer_id")
    rp = R["Related Party List"]
    lan = P.pick("active_old", 1)[0]
    cid = P.cust_of(lan)
    P.setv("Customer Master", cm.customer_id == cid, "pan", rp.pan.iloc[0])
    P.add("BR-03", "Customer Master", cid, "Borrower PAN matches a director in the related-party list", "customer_id")
    hr = R["HR Master"]
    lan = P.pick("active_old", 1)[0]
    cid = P.cust_of(lan)
    P.setv("Customer Master", cm.customer_id == cid, "bank_account_no", hr.bank_account_no.iloc[5])
    P.add("IP-05", "Customer Master", cid, "Borrower bank account belongs to an employee", "customer_id")
    lan = P.pick("active_new", 1)[0]
    d = R["Disbursement Report"]
    P.setv("Disbursement Report", d.lan == lan, "disbursement_mode", "CASH")
    P.add("BR-10", "Disbursement Report", lan, "Loan disbursed in cash")
    lan = P.pick("active_old", 1, where=lambda d: d.product_code.isin(["PL", "TW"]))[0]
    P.setv("Loan Master", lm.lan == lan, "bureau_score", 560)
    P.add("BR-08", "Loan Master", lan, "Bureau score 560 below the product cut-off")
    lan = P.pick("active_new", 1, where=lambda d: d.disbursement_date.dt.month < TS(P.cfg.period_end).month)[0]
    d = R["Disbursement Report"]
    m = d.lan == lan
    P.setv("Disbursement Report", m, "booking_date",
           d.loc[m, "disbursement_date"].map(lambda v: TS(month_end(v.date()) + timedelta(days=2))))
    P.add("CT-01", "Disbursement Report", lan, "Booked in the month after the bank debit")

    # ---------------- 10. cut-off / journals
    j = R["GL Journals / Transaction Log"]
    v = j.voucher_no.iloc[len(j) // 2]
    P.setv("GL Journals / Transaction Log", j.voucher_no == v, "checker_id", j.loc[j.voucher_no == v, "maker_id"])
    P.add("IP-03", "GL Journals / Transaction Log", v, "Maker and checker are the same user", "voucher_no")
    v2 = j.voucher_no.iloc[len(j) // 3]
    lft = hr[hr.user_status == "INACTIVE"].iloc[0]
    P.setv("GL Journals / Transaction Log", j.voucher_no == v2, "maker_id", lft.maker_id)
    P.add("IP-03", "GL Journals / Transaction Log", v2, "Entry made by a user who had left", "voucher_no")
    v3 = j.voucher_no.iloc[len(j) // 4]
    m = j.voucher_no == v3
    vd = j.loc[m, "value_date"].iloc[0]
    sun = vd + pd.Timedelta(days=(6 - vd.weekday()) % 7 or 7)
    P.setv("GL Journals / Transaction Log", m, "entry_date", sun + pd.Timedelta(hours=2, minutes=37))
    P.add(["IP-04", "CT-08"], "GL Journals / Transaction Log", v3, "Entry posted at 02:37 on a Sunday, after its value date",
          "voucher_no")

    # ---------------- A21: fraud networks & anomalies
    lan = P.pick("active_old", 1)[0]
    cid = P.cust_of(lan)
    src = cm[cm.customer_id == cid].copy()
    nm = src.customer_name.iloc[0]
    src["customer_id"] = "CUS9900001"
    src["customer_name"] = nm[:-1] + ("a" if nm[-1] != "a" else "e")
    src["pan"] = "ZZZPZ" + "1234" + "Z"
    src["mobile_no"], src["email"] = "6000000001", "dup.borrower@mail.example.in"
    src["bank_account_no"], src["ckyc_no"] = "61000000000001", "99000000000001"
    src["address"] = src.address.iloc[0].replace(",", " ,", 1)
    P.append_rows("Customer Master", src)
    P.add("FN-02", "Customer Master", "CUS9900001", f"Near-duplicate of {cid}: same DOB and father's name, name typo",
          "customer_id", touch=[cid])
    cm = R["Customer Master"]
    lan = P.pick("active_old", 1)[0]
    cid = P.cust_of(lan)
    br = R["Branch Master"]
    home = lm.loc[lm.lan == lan, "branch_code"].iloc[0]
    st = br.loc[br.branch_code == home, "state"].iloc[0]
    far = br[br.state != st].iloc[0]
    P.setv("Customer Master", cm.customer_id == cid, "pin_code", far.branch_pin_code)
    P.setv("Customer Master", cm.customer_id == cid, "state", far.state)
    P.add("FN-07", "Customer Master", cid, f"Borrower lives in {far.state}, branch is in {st}", "customer_id")
    a = R["Application Data"]
    t0 = TS(P.cfg.period_end) - pd.Timedelta(days=25)
    burst = pd.DataFrame([{"application_id": f"APP-VEL-{k}", "device_id": "DEV-VELOCITY-01",
                           "application_date": t0 + pd.Timedelta(days=2 * k), "mobile_no": f"700000000{k}",
                           "email": f"vel{k}@mail.example.in", "address": f"{k} Velocity Road, City",
                           "dealer_code": "DL0001", "customer_id": None, "lan": None} for k in range(4)])
    P.append_rows("Application Data", burst)
    for k in range(4):
        P.add("FN-08", "Application Data", f"APP-VEL-{k}", "Four applications from one device in 7 days",
              "application_id")
    lan = P.pick("active_new", 1, where=lambda d: d.product_code == "TW")
    if lan:
        dc = lm.loc[lm.lan == lan[0], "dealer_code"].iloc[0]
        price = R["Dealer Price List"].set_index("dealer_code").asset_cost[dc]
        P.setv("Loan Master", lm.lan == lan[0], "asset_cost", round(price * 1.3, -2))
        P.setv("Loan Master", lm.lan == lan[0], "invoice_date",
               lm.loc[lm.lan == lan[0], "disbursement_date"] + pd.Timedelta(days=6))
        P.add("FN-09", "Loan Master", lan[0], "Invoice 30% above dealer price list and dated after disbursement")
    ag = R["Agent Collection Register"]
    lan = P.pick(lm[lm.lan.isin(ag.lan) & lm.lan.isin(P.pools["active_old"].lan)], 1)
    if lan:
        rn = ag.loc[ag.lan == lan[0], "receipt_no"].iloc[-1]
        P.setv("Agent Collection Register", ag.receipt_no == rn, "deposit_date",
               ag.loc[ag.receipt_no == rn, "receipt_date"] + pd.Timedelta(days=9))
        P.add("FN-10", "Agent Collection Register", lan[0], "Cash deposited 9 days after collection", touch=[rn])
    lan = P.pick("active_old", 1)[0]
    disb = R["Disbursement Report"]
    c = R["Collection Report"]
    other_utr = disb.utr_no.iloc[0]
    rn = c.loc[c.lan == lan, "receipt_no"].iloc[-1]
    P.setv("Collection Report", c.receipt_no == rn, "utr_no", other_utr)
    P.add("FN-05", "Collection Report", lan, "EMI paid with the same UTR as another loan's disbursement",
          touch=[rn, disb.lan.iloc[0]])
    ev = R["Event Log"]
    lan = P.pick(lm[lm.lan.isin(ev.lan) & lm.lan.isin(P.pools["active_new"].lan)], 1)
    if lan:
        m = (ev.lan == lan[0]) & (ev.event_name == "DISBURSED")
        P.setv("Event Log", m, "event_timestamp", ev.loc[m, "approval_timestamp"] - pd.Timedelta(hours=3))
        P.add("IP-01", "Event Log", lan[0], "DISBURSED event logged before CREDIT_APPROVED")

    # ---------------- A21: ECL / EIR / transfers / recovery / regulatory
    br_ = R["Bureau Refresh File"]
    lan = P.pick("active_old", 1)[0]
    cid = P.cust_of(lan)
    P.setv("Bureau Refresh File", br_.customer_id == cid, "current_bureau_score",
           (br_.loc[br_.customer_id == cid, "current_bureau_score"] - 160).clip(lower=300))
    P.setv("Bureau Refresh File", br_.customer_id == cid, "external_dpd", 75)
    P.add("EC-05", "Bureau Refresh File", lan, "Bureau score fell 160 points and 75 DPD elsewhere, loan still Stage 1")
    ei = R["EIR Schedule"]
    lan = P.pick(lm[lm.lan.isin(clw.loc[clw.closure_date <= Tp, "lan"])], 1)
    if lan:
        r = ei.iloc[[0]].copy()
        r["lan"], r["as_on_date"], r["unamortised_fee_amount"], r["eir_amortisation_amount"] = lan[0], T, 1800.0, 0.0
        P.append_rows("EIR Schedule", r)
        P.add("EI-03", "EIR Schedule", lan[0], "Unamortised fee still carried after closure (not released)", as_on=T)
    asg = R["Assignment Register"]
    lan = P.pick(lm[lm.lan.isin(asg.lan)], 1)
    if lan:
        P.setv("Assignment Register", asg.lan == lan[0], "assignment_date",
               lm.loc[lm.lan == lan[0], "disbursement_date"].iloc[0] + pd.Timedelta(days=60))
        P.add("DT-04", "Assignment Register", lan[0], "Assigned 60 days after disbursement, before the minimum holding period")
    rp = R["Repossession Register"]
    lan = P.pick(lm[lm.lan.isin(rp.lan)], 1)
    if lan:
        P.setv("Repossession Register", rp.lan == lan[0], "valuation_amount",
               (rp.loc[rp.lan == lan[0], "sale_proceeds_amount"] * 2.5).round(-2))
        P.add("RE-02", "Repossession Register", lan[0], "Sold at 40% of the valuation")
    lt = R["Legal Tracker"]
    lan = P.pick(lm[lm.lan.isin(lt.lan)], 1)
    if lan:
        P.setv("Legal Tracker", lt.lan == lan[0], "last_acknowledgement_date", TS(P.cfg.period_end) - pd.Timedelta(days=1300))
        P.add("RE-05", "Legal Tracker", lan[0], "Last acknowledgement 3.5 years ago: recovery may be time-barred")
    crl = R["CRILC Return"]
    if len(crl):
        q = crl[crl.as_on_date == crl.as_on_date.max()]
        k = q.index[0]
        cid = crl.loc[k, "customer_id"]
        P.setv("CRILC Return", crl.index == k, "sma_status", "SMA-2" if crl.loc[k, "sma_status"] == "STD" else "STD")
        P.add("RG-01", "CRILC Return", cid, "SMA status in CRILC does not match DPD", "customer_id",
              as_on=crl.loc[k, "as_on_date"])
    lan = P.pick("active_old", 1, where=lambda d: d.product_code == "MFI")
    if lan:
        cid = P.cust_of(lan[0])
        P.setv("Customer Master", cm.customer_id == cid, "household_income", 2500.0)
        P.add("RG-07", "Customer Master", cid, "MFI borrower's repayments exceed 50% of household income",
              "customer_id")
    dlg = R["DLG Register"]
    m = dlg.as_on_date == dlg.as_on_date.max()
    P.setv("DLG Register", m, "dlg_amount", (dlg.loc[m, "dlg_amount"] * 1.6).round(2))
    P.add("RG-08", "DLG Register", f"DLG|{dlg.as_on_date.max().date()}", "DLG cover 7.2% of the portfolio, above the 5% cap",
          "pool|date", as_on=dlg.as_on_date.max())


# ============================================================================


NOT_PLANTED = {
    "DL-15": "Occurs naturally (overdue loans past maturity are in the book); listing check",
    "AC-10": "Statistical outlier test; run on the natural amount distribution",
    "NP-04": "Portfolio roll-forward; breaks from other plants flow into it",
    "NP-07": "Appropriation on NPA loans; covered through II-09 style allocation",
    "NP-11": "Migration matrix; natural migrations exist",
    "NP-13": "Ageing table; recompute from EAD",
    "NP-15": "No co-borrower link column in A25 beyond guarantor_id",
    "NP-24": "Portfolio coverage ratio trend",
    "CL-09": "Advance receipts: see II-08 plant",
    "BR-04": "Early defaults occur naturally; listing check",
    "BR-05": "Concentration listing",
    "BR-06": "Dealer risk ranking",
    "BR-07": "Quick closures occur naturally (early foreclosures)",
    "BR-09": "Override listing from change log",
    "BR-11": "Quick mortality occurs naturally",
    "CT-02": "Cut-off of accrual: no planted case",
    "CT-03": "Collection cut-off: cheque clearing lag occurs naturally",
    "CT-04": "Closure cut-off",
    "CT-05": "Trend analysis",
    "CT-06": "Benford test on natural amounts",
    "CT-07": "Subsequent events (post period data not generated)",
    "II-06": "Post-maturity interest: no accrual on matured loans in the clean book",
    "II-10": "Portfolio yield trend",
    "II-12": "Income GL mapping at GL level only",
    "DCI-00": "Planted on the Data Extraction Log at render time (see DCI-01)",
}


def coverage(truth: pd.DataFrame) -> pd.DataFrame:
    rows = []
    planted = set(truth.check_ref)
    from .validate import CHECKS
    for p in spec.procedures():
        ref = p["ref"]
        if ref in planted:
            status = "planted"
        elif ref in NOT_PLANTED:
            status = "not planted"
        elif p["sheet"] == "A21":
            status = "not planted"
        else:
            status = "not planted"
        rows.append({"sheet": p["sheet"], "ref": ref, "name": p["name"], "priority": p["priority"],
                     "status": status, "planted_cases": int((truth.check_ref == ref).sum()),
                     "reference_check": ref in CHECKS,
                     "note": NOT_PLANTED.get(ref, "" if ref in planted else
                                             "Model / portfolio-level procedure: test by recompute against the clean book")})
    return pd.DataFrame(rows)


def plant(R: dict[str, pd.DataFrame], cfg) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, set]:
    """Plant all anomalies. Returns (reports, truth, touched)."""
    from .reports import cast_types, extraction_log
    R = {k: v.copy() for k, v in R.items()}
    P = Planter(R, cfg, cfg.seed + 101)
    plant_all(P)
    # re-cast types (planting can upcast) and rebuild the extraction log, then tamper with it
    for rep in R:
        R[rep] = cast_types(rep, R[rep])
    R["Data Extraction Log"] = cast_types("Data Extraction Log",
                                          extraction_log({k: v for k, v in R.items() if k != "Data Extraction Log"}, cfg))
    log = R["Data Extraction Log"]
    m = log.report_name == "Disbursement Report"
    log.loc[m, "control_total_amount"] = log.loc[m, "control_total_amount"] + 12_345.67
    P.add("DCI-01", "Data Extraction Log", "Disbursement Report", "Control total differs from the report by Rs 12,345.67",
          "report")
    m = log.report_name == "EAD"
    log.loc[m, "record_count"] = log.loc[m, "record_count"] + 3
    P.add("DCI-01", "Data Extraction Log", "EAD", "Record count 3 more than the rows received", "report")
    m = log.report_name == "Collection Report"
    log.loc[m, "query_parameters"] = None
    P.add("DCI-00", "Data Extraction Log", "Collection Report", "Extraction parameters not recorded", "report")
    m = log.report_name == "NPA Report"
    log.loc[m, "as_on_date"] = TS(cfg.period_end) - pd.Timedelta(days=31)
    P.add("DCI-09", "Data Extraction Log", "NPA Report", "NPA Report extracted at a different as-on date", "report")
    touched = P.touched | set(P.used_lan)
    lmc = R["Loan Master"].drop_duplicates("lan").set_index("lan").customer_id
    touched |= {lmc[x] for x in list(touched) if x in lmc.index}
    truth = pd.DataFrame(P.truth)
    from .render import slug
    truth.insert(2, "report_slug", truth.report.map(slug))
    truth.insert(0, "case_id", [f"C{i + 1:04d}" for i in range(len(truth))])
    return R, truth, touched
