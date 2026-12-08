"""Turn the simulated truth into the 42 A24 reports, in A25 standard names."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

from . import masters as M
from . import spec
from .calendar_util import add_months, month_end, month_ends, next_business_day
from .finance import monthly_irr
from .simulate import World

DISB_ACCOUNT = "50100123456789"
COLL_ACCOUNT = "50200987654321"
POOL_ID = "DA-2026-01"
DIGITAL_PARTNER_SHARE = 0.3
CRILC_THRESHOLD = 5_000_000  # Rs 50 lakh, scaled down from Rs 5 crore for a small synthetic book


def _xirr_vec(flows: np.ndarray, t_years: np.ndarray) -> float:
    lo, hi = -0.9, 5.0
    for _ in range(100):
        mid = (lo + hi) / 2
        v = float(np.sum(flows / (1 + mid) ** t_years))
        if v > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _r2(x):
    return float(round(float(x) + 0.0, 2))


def build_reports(w: World) -> dict[str, pd.DataFrame]:
    cfg = w.cfg
    rng = np.random.default_rng(cfg.seed + 7)
    p0, p1 = cfg.period_start, cfg.period_end
    loans, custs, tapes = w["_loans"], w["_customers"], w["_tapes"]
    sched, rec, nach = w["_schedule"], w["_receipts"], w["_nach"]
    br, dl, hr = w["_branches"], w["_dealers"], w["_hr"]
    tape_dates = sorted(tapes.as_on_date.unique())
    quarter_ends = [d for d in tape_dates if d.month in (3, 6, 9, 12)]
    cust_by_id = custs.set_index("customer_id")
    dealer_by = dl.set_index("dealer_code")
    out: dict[str, pd.DataFrame] = {}
    in_win = lambda s: (s >= p0) & (s <= p1)  # noqa: E731

    # ---------------- masters
    out["Loan Master"] = loans.copy()
    out["Customer Master"] = custs.copy()
    out["Product Master / Rate Grid"] = M.product_master()
    out["Authority Matrix"] = M.authority_matrix()
    out["ECL Model"] = M.ecl_model()
    out["Holiday Calendar"] = M.holiday_calendar()
    out["Branch Master"] = br.copy()
    out["Dealer Price List"] = dl[["dealer_code", "asset_cost"]].copy()
    out["HR Master"] = hr.copy()
    out["Related Party List"] = w["_related"].copy()

    # ---------------- disbursement + bank debit
    d = loans[in_win(loans.disbursement_date)].copy()
    d["tranche_no"] = 1
    d["bank_debit_date"] = d.disbursement_date
    d["utr_no"] = [f"UTRD{dt:%y%m%d}{i:07d}" for i, dt in zip(range(len(d)), d.disbursement_date)]
    dealer_paid = d.dealer_code != "DIRECT"
    d["bank_account_no"] = np.where(dealer_paid, d.dealer_code.map(dealer_by.dealer_account_no),
                                    d.customer_id.map(cust_by_id.bank_account_no))
    d["beneficiary_name"] = np.where(dealer_paid, d.dealer_code.map(dealer_by.dealer_name),
                                     d.customer_id.map(cust_by_id.customer_name))
    d["dealer_account_no"] = d.dealer_code.map(dealer_by.dealer_account_no)
    d["tranche_amount"] = d.disbursed_amount
    d["tranche_date"] = d.disbursement_date
    d["disbursement_mode"] = np.where(d.net_disbursed_amount >= 200_000, "RTGS", "NEFT")
    out["Disbursement Report"] = d

    # ---------------- schedule (loans live at any point in the window)
    live = loans[(loans.loan_status.isin(["ACTIVE", "ASSIGNED"])) | loans.lan.isin(
        set(w["_closures"].lan if len(w["_closures"]) else []) | set(w["_writeoffs"].lan if len(w["_writeoffs"]) else []))]
    out["Repayment Schedule"] = sched[sched.lan.isin(live.lan)].copy()

    # ---------------- EAD / NPA / Interest
    ead = tapes.copy()
    # extension columns (not in A25): months on book, GBV and its covered / uncovered split
    disb = pd.to_datetime(ead.disbursement_date)
    asof = pd.to_datetime(ead.as_on_date)
    ead["mob"] = (asof.dt.year - disb.dt.year) * 12 + asof.dt.month - disb.dt.month
    ead["gross_book_value"] = ead.ead_amount
    by_lan = loans.set_index("lan")
    secured = ead.lan.map(by_lan.security_type).fillna("UNSECURED") != "UNSECURED"
    security = ead.lan.map(by_lan.asset_cost).fillna(0.0).astype(float)
    ead["covered_amount"] = np.where(secured, np.minimum(ead.gross_book_value, security), 0.0).round(2)
    ead["uncovered_amount"] = (ead.gross_book_value - ead.covered_amount).round(2)
    out["EAD"] = ead
    npa = ead[(ead.dpd > 0) | ead.npa_flag | ead.upgrade_date.notna()].copy()
    npa["pan"] = npa.customer_id.map(cust_by_id.pan)
    npa["recovery_amount"] = 0.0
    out["NPA Report"] = npa
    itf = ead.copy()
    itf["opening_principal"] = itf.int_opening_principal
    itf["penal_charge_amount"] = 0.0
    out["Interest File"] = itf

    # ---------------- collections
    r = rec[in_win(rec.receipt_date)].copy().sort_values(["receipt_date", "lan"]).reset_index(drop=True)
    r["receipt_no"] = [f"RCT{dt:%y%m}{i:07d}" for i, dt in zip(range(1, len(r) + 1), r.receipt_date)]
    r["utr_no"] = [None if m == "CASH" else f"UTRC{dt:%y%m%d}{i:07d}" for i, (m, dt) in
                   enumerate(zip(r.receipt_mode, r.receipt_date))]
    r["clearing_date"] = [next_business_day(dt + timedelta(days=2)) if m == "CHEQUE" else dt
                          for m, dt in zip(r.receipt_mode, r.receipt_date)]
    r["reversal_date"] = None
    r["advance_receipt_amount"] = 0.0
    r["advance_adjusted_date"] = None
    r["suspense_amount"] = 0.0
    r["penal_charge_amount"] = 0.0
    r["bounce_charge_rate"] = None
    r["prepayment_charge_amount"] = r.foreclosure_charge_amount
    r["part_payment_amount"] = 0.0
    r["customer_id"] = r.lan.map(loans.set_index("lan").customer_id)
    r["receipt_status"] = "CLEARED"
    due_map = sched.set_index(["lan", "instalment_no"]).due_date
    r["dpd"] = [max(0, (dt - due_map[(l, ins[0] + 1)]).days) if ins else 0
                for l, dt, ins in zip(r.lan, r.receipt_date, r.instalments)]
    out["Collection Report"] = r

    # ---------------- closures / write-offs / repos
    cl = w["_closures"]
    out["Closed Loan List"] = cl[in_win(cl.closure_date)].copy() if len(cl) else cl
    out["Write-off Register"] = w["_writeoffs"].copy()
    out["Repossession Register"] = w["_repos"].copy()

    # ---------------- agent collections
    cash = r[r.receipt_mode == "CASH"].copy()
    cash["deposit_date"] = [next_business_day(dt + timedelta(days=int(k))) for dt, k in
                            zip(cash.receipt_date, rng.integers(0, 2, len(cash)))]
    out["Agent Collection Register"] = cash

    # ---------------- NACH
    n = nach[in_win(nach.presentation_date)].copy()
    n["nach_bank"] = n.lan.map(loans.set_index("lan").customer_id).map(
        lambda c: ["HDFC", "ICIC", "SBIN", "UTIB", "KKBK", "PUNB"][int(c[-1]) % 6])
    out["NACH Presentation Report"] = n

    # ---------------- bank statement
    rows = []
    for x in d.itertuples():
        rows.append({"bank_account_no": DISB_ACCOUNT, "txn_date": x.disbursement_date, "utr_no": x.utr_no,
                     "debit_amount": x.net_disbursed_amount, "credit_amount": 0.0,
                     "narration": f"{x.disbursement_mode}/{x.utr_no}/{x.beneficiary_name}/{x.lan}",
                     "value_date": x.disbursement_date, "lan": x.lan})
    for x in r[r.receipt_mode != "CASH"].itertuples():
        rows.append({"bank_account_no": COLL_ACCOUNT, "txn_date": x.clearing_date, "utr_no": x.utr_no,
                     "debit_amount": 0.0, "credit_amount": x.receipt_amount,
                     "narration": f"{x.receipt_mode}/{x.utr_no}/{x.lan}", "value_date": x.clearing_date, "lan": x.lan})
    dep = cash.groupby(["agent_id", "deposit_date"], as_index=False).receipt_amount.sum()
    for i, x in enumerate(dep.itertuples()):
        utr = f"CDEP{x.deposit_date:%y%m%d}{i:06d}"
        rows.append({"bank_account_no": COLL_ACCOUNT, "txn_date": x.deposit_date, "utr_no": utr,
                     "debit_amount": 0.0, "credit_amount": _r2(x.receipt_amount),
                     "narration": f"CASH DEPOSIT/{x.agent_id}", "value_date": x.deposit_date, "lan": None})
    out["Bank Statement"] = pd.DataFrame(rows)

    # ---------------- penny drop
    pdrop = d[["lan", "bank_account_no", "beneficiary_name", "disbursement_date"]].copy()
    pdrop["penny_drop_status"] = "SUCCESS"
    pdrop["verification_date"] = [dt - timedelta(days=int(k)) for dt, k in
                                  zip(pdrop.disbursement_date, rng.integers(1, 4, len(pdrop)))]
    out["Penny-check Report"] = pdrop

    # ---------------- KFS (loans sanctioned in the window) with XIRR APR
    kfs = loans[in_win(loans.sanction_date)].copy()
    sched_g = {k: g for k, g in sched[sched.lan.isin(kfs.lan)].groupby("lan")}
    aprs = []
    for x in kfs.itertuples():
        g = sched_g[x.lan]
        net = x.disbursed_amount - x.processing_fee - x.insurance_amount - x.other_charges
        flows = np.concatenate([[-net], g.emi_amount.to_numpy()])
        t = np.array([0.0] + [(dd - x.disbursement_date).days / 365.0 for dd in g.due_date])
        aprs.append(round(_xirr_vec(flows, t) * 100, 2))
    kfs["kfs_apr_pct"] = aprs
    kfs["kfs_date"] = kfs.sanction_date
    out["KFS"] = kfs

    # ---------------- EIR schedule
    eir_rows = []
    live_t = loans[loans.lan.isin(ead.lan)]
    sched_l = {k: g for k, g in sched[sched.lan.isin(live_t.lan)].groupby("lan")}
    ead_keys = set(zip(ead.lan, ead.as_on_date))
    for x in live_t.itertuples():
        g = sched_l[x.lan]
        inst = g.emi_amount.to_numpy()
        prin = g.principal_due.to_numpy()
        net_fee = x.processing_fee + x.subvention_amount - x.dsa_commission_amount
        c0 = x.disbursed_amount - net_fee
        re = monthly_irr(c0, inst)
        ac = c0 * np.cumprod(np.full(len(inst), 1 + re)) - np.array(
            [np.sum(inst[: k + 1] * (1 + re) ** (k - np.arange(k + 1))) for k in range(len(inst))])
        bal = x.disbursed_amount - np.cumsum(prin)
        unam = np.concatenate([[net_fee], bal - ac])
        dues = g.due_date.tolist()
        prev_k = None
        for T in month_ends(x.disbursement_date, p1):
            k = sum(1 for dd in dues if dd <= T)
            if (x.lan, T) in ead_keys:
                amort = unam[prev_k] - unam[k] if prev_k is not None else net_fee - unam[k]
                eir_rows.append({"lan": x.lan, "as_on_date": T, "eir_pct": round(re * 1200, 4),
                                 "unamortised_fee_amount": _r2(max(unam[k], 0.0) if k < len(inst) else 0.0),
                                 "eir_amortisation_amount": _r2(amort)})
            prev_k = k
    out["EIR Schedule"] = pd.DataFrame(eir_rows)

    # ---------------- bureau refresh (customers with a live loan at period end)
    last = ead[ead.as_on_date == p1]
    bc = last.groupby("customer_id").agg(dpd=("dpd", "max")).reset_index()
    bc = bc.merge(custs[["customer_id", "bureau_score", "pan"]], on="customer_id")
    emi_by_c = loans[loans.lan.isin(last.lan)].groupby("customer_id").emi_amount.sum()
    bc["current_bureau_score"] = [int(np.clip(s - (dpd > 30) * 60 + rng.normal(0, 12), 300, 900)) if s else 0
                                  for s, dpd in zip(bc.bureau_score, bc.dpd)]
    bc["external_dpd"] = 0
    bc["total_obligation_amount"] = [float(round(emi_by_c.get(c, 0) * rng.uniform(1.0, 1.4), 2)) for c in bc.customer_id]
    bc["as_on_date"] = p1
    out["Bureau Refresh File"] = bc

    # ---------------- overlays
    orow = []
    for T in quarter_ends:
        s = ead[ead.as_on_date == T].groupby("product_code").provision_amount.sum()
        for pcode, v in s.items():
            orow.append({"product_code": pcode, "as_on_date": T, "overlay_amount": _r2(v * 0.02),
                         "stage": None, "approval_ref": f"BOARD/ECL/{T:%Y%m}"})
    out["Overlay Register"] = pd.DataFrame(orow)

    # ---------------- application data (all loans + 10% rejected applications)
    app = loans[["lan", "customer_id", "application_date", "dealer_code"]].copy()
    app = app.merge(custs[["customer_id", "mobile_no", "email", "address", "device_id"]], on="customer_id", how="left")
    rej = []
    for i in range(len(loans) // 10):
        dt = cfg.book_start + timedelta(days=int(rng.integers(0, (p1 - cfg.book_start).days)))
        rej.append({"lan": None, "customer_id": None, "application_date": dt, "dealer_code": None,
                    "mobile_no": f"7{rng.integers(10**8, 10**9 - 1)}", "email": f"applicant{i}@mail.example.in",
                    "address": f"{i + 1}/R, Applicant Lane, City", "device_id": f"DEV-R{i:011d}"})
    app = pd.concat([app, pd.DataFrame(rej)], ignore_index=True).sort_values("application_date").reset_index(drop=True)
    app["application_id"] = [f"APP{i + 1:08d}" for i in range(len(app))]
    out["Application Data"] = app

    # ---------------- event log for loans disbursed in the window
    ev = []
    makers = hr[(hr.role == "OPS") & (hr.user_status == "ACTIVE")].maker_id.tolist()
    for x in d.itertuples():
        appr_ts = datetime.combine(x.sanction_date, time(int(rng.integers(11, 17)), int(rng.integers(0, 60))))
        mk = str(rng.choice(makers))
        seq = [("APPLICATION_CREATED", x.application_date, mk), ("KYC_VERIFIED", x.application_date, mk),
               ("CREDIT_APPROVED", x.sanction_date, x.sanction_approver_id),
               ("AGREEMENT_SIGNED", x.disbursement_date, mk), ("DISBURSED", x.disbursement_date, x.checker_id)]
        hours = [10, 12, None, 10, 15]
        for (name, dt, who), h in zip(seq, hours):
            ts = appr_ts if h is None else datetime.combine(dt, time(h, int(rng.integers(0, 60))))
            if name == "KYC_VERIFIED" and x.application_date == x.sanction_date:
                ts = datetime.combine(dt, time(10, 59))
            if name in ("AGREEMENT_SIGNED", "DISBURSED") and x.disbursement_date == x.sanction_date:
                ts = appr_ts + timedelta(minutes=30 if name == "AGREEMENT_SIGNED" else 60)
            ev.append({"lan": x.lan, "event_name": name, "event_timestamp": ts, "approval_timestamp": appr_ts,
                       "maker_id": who})
    out["Event Log"] = pd.DataFrame(ev)

    # ---------------- change log (legitimate, approved changes)
    chg = []
    chk = hr[(hr.role == "CHK") & (hr.user_status == "ACTIVE")].maker_id.tolist()
    sample = loans[loans.loan_status == "ACTIVE"].sample(frac=0.02, random_state=cfg.seed)
    for x in sample.itertuples():
        dt = next_business_day(p0 + timedelta(days=int(rng.integers(0, (p1 - p0).days - 5))))
        chg.append({"lan": x.lan, "field_changed": "CUSTOMER_EMAIL", "change_date": dt,
                    "old_value": "old." + str(x.customer_id).lower() + "@mail.example.in",
                    "new_value": cust_by_id.email.get(x.customer_id), "maker_id": str(rng.choice(makers)),
                    "checker_id": str(rng.choice(chk))})
    for x in w["_assigned"].itertuples():
        chg.append({"lan": x.lan, "field_changed": "LOAN_STATUS", "change_date": x.assignment_date,
                    "old_value": "ACTIVE", "new_value": "ASSIGNED", "maker_id": str(rng.choice(makers)),
                    "checker_id": str(rng.choice(chk))})
    out["Audit Trail / Change Log"] = pd.DataFrame(chg)

    # ---------------- rate resets for floating loans (benchmark flat in the window)
    rr = []
    for q in [date(p0.year, m, 1) for m in (7, 10) if date(p0.year, m, 1) >= p0]:
        fl = loans[(loans.rate_type == "FLOATING") & (loans.disbursement_date < q)
                   & loans.lan.isin(ead[ead.as_on_date >= q].lan)]
        for x in fl.itertuples():
            rr.append({"lan": x.lan, "reset_date": q, "benchmark_pct": M.BENCHMARK_PCT,
                       "spread_pct": round(x.roi_pct - M.BENCHMARK_PCT, 4), "roi_before_pct": x.roi_pct,
                       "roi_after_pct": x.roi_pct})
    out["Rate Reset Log"] = pd.DataFrame(rr)

    # ---------------- assignment register
    asg = w["_assigned"].copy()
    paid_before = rec[rec.receipt_date <= asg.assignment_date.iloc[0]].groupby("lan").principal_allocated.sum() \
        if len(asg) else pd.Series(dtype=float)
    asg["outstanding_principal"] = [_r2(a - paid_before.get(l, 0.0)) for l, a in zip(asg.lan, asg.disbursed_amount)]
    asg["assignment_type"] = "DA"
    asg["retained_pct"] = 10.0
    asg["pool_id"] = POOL_ID
    asg["credit_enhancement_amount"] = 0.0
    asg["investor_yield_pct"] = 9.5
    asg["servicing_fee_pct"] = 0.5
    asg["investor_share_pct"] = 90.0
    asg["partner_share_pct"] = None
    asg["eis_receivable_amount"] = 0.0
    asg["sr_value_amount"] = None
    asg["remittance_date"] = asg.assignment_date
    asg["sale_proceeds_amount"] = (asg.outstanding_principal * 0.9).round(2)
    coll = r.groupby("lan").receipt_amount.sum()
    asg["receipt_amount"] = [_r2(coll.get(l, 0.0)) for l in asg.lan]
    asg["interest_income"] = None
    asg["npa_date"] = None
    out["Assignment Register"] = asg

    # ---------------- CIC
    cic = []
    clos = out["Closed Loan List"]
    for T in tape_dates:
        e = ead[ead.as_on_date == T]
        cic.append(pd.DataFrame({"lan": e.lan, "as_on_date": T, "reported_outstanding": e.outstanding_principal,
                                 "reported_dpd": e.dpd, "reported_asset_class": e.asset_class,
                                 "reported_status": "ACTIVE"}))
        prevT = month_end(add_months(T, -1))
        c = clos[(clos.closure_date > prevT) & (clos.closure_date <= T)] if len(clos) else clos
        if len(c):
            cic.append(pd.DataFrame({"lan": c.lan, "as_on_date": T, "reported_outstanding": 0.0, "reported_dpd": 0,
                                     "reported_asset_class": "STD", "reported_status": "CLOSED"}))
    out["CIC Submission File"] = pd.concat(cic, ignore_index=True)

    # ---------------- insurer / dealer statements
    ins = d[(d.insurance_amount > 0) | (d.dealer_code != "DIRECT")].copy()
    ins["insurance_remitted_amount"] = ins.insurance_amount
    ins["remittance_date"] = [next_business_day(dt + timedelta(days=int(k))) for dt, k in
                              zip(ins.disbursement_date, rng.integers(0, 10, len(ins)))]
    ins["dealer_payable_amount"] = np.where(ins.dealer_code != "DIRECT", ins.net_disbursed_amount, 0.0)
    ins["gst_amount"] = (ins.processing_fee * 0.18).round(2)
    out["Insurer / Dealer Statements"] = ins

    # ---------------- legal tracker
    lt = ead[(ead.as_on_date == p1) & ead.npa_flag & (ead.dpd > 180)][["lan", "npa_date"]].copy()
    wo = w["_writeoffs"]
    if len(wo):
        lt = pd.concat([lt, wo[["lan", "npa_date"]]], ignore_index=True)
    lt["legal_status"] = rng.choice(["NOTICE_SENT", "SEC_138_FILED", "ARBITRATION", "SARFAESI_13_2"], len(lt))
    lt["last_acknowledgement_date"] = [p1 - timedelta(days=int(k)) for k in rng.integers(10, 300, len(lt))]
    lt["recovery_amount"] = 0.0
    out["Legal Tracker"] = lt

    # ---------------- CRILC
    cr = []
    for T in quarter_ends:
        e = ead[ead.as_on_date == T]
        g = e.groupby("customer_id").agg(outstanding_principal=("outstanding_principal", "sum"),
                                         dpd=("dpd", "max"), npa=("npa_flag", "max"))
        g = g[g.outstanding_principal >= CRILC_THRESHOLD].reset_index()
        g["sma_status"] = [("NPA" if npa else "STD" if dp == 0 else "SMA-0" if dp <= 30 else "SMA-1" if dp <= 60
                            else "SMA-2") for dp, npa in zip(g.dpd, g.npa)]
        g["as_on_date"] = T
        cr.append(g)
    out["CRILC Return"] = pd.concat(cr, ignore_index=True)

    # ---------------- regulatory returns
    rg = []
    for T in quarter_ends:
        e = ead[ead.as_on_date == T]
        lines = {"GROSS_ADVANCES": e.outstanding_principal.sum(),
                 "GROSS_NPA": e.loc[e.npa_flag, "outstanding_principal"].sum(),
                 "PROVISIONS_TOTAL": e.provision_amount.sum(),
                 "PROVISIONS_NPA": e.loc[e.npa_flag, "provision_amount"].sum()}
        lines["NET_NPA"] = lines["GROSS_NPA"] - lines["PROVISIONS_NPA"]
        for pcode, v in e.groupby("product_code").outstanding_principal.sum().items():
            lines[f"ADVANCES_{pcode}"] = v
        for k, v in lines.items():
            rg.append({"return_line_item": k, "as_on_date": T, "return_value": _r2(v)})
    out["Regulatory Returns"] = pd.DataFrame(rg)

    # ---------------- DLG (digital-partner personal loans)
    pl = loans[(loans.product_code == "PL") & (loans.disbursement_date >= date(2024, 4, 1))]
    dig = pl.sample(frac=DIGITAL_PARTNER_SHARE, random_state=cfg.seed)
    dlg = []
    for T in quarter_ends:
        e = ead[(ead.as_on_date == T) & ead.lan.isin(dig.lan)]
        dlg.append(pd.DataFrame({"lan": e.lan, "as_on_date": T,
                                 "dlg_amount": (e.disbursed_amount * 0.045).round(2)}))
    out["DLG Register"] = pd.concat(dlg, ignore_index=True)

    # ---------------- GL / TB and journals
    out["GL/TB"], out["GL Journals / Transaction Log"] = _gl(w, out, rng)

    # ---------------- exception log (filled by the app, empty here)
    out["Exception Log"] = pd.DataFrame(columns=["lan", "exception_ref", "exception_weight"])

    # ---------------- data extraction log (built last)
    out["Data Extraction Log"] = pd.DataFrame()
    return out


GL = {
    "110100": "Loans and advances - principal",
    "110200": "Interest receivable on loans",
    "119100": "Impairment allowance (ECL)",
    "250100": "Unamortised processing fee (EIR deferral)",
    "410100": "Interest income on loans",
    "410200": "Fee income - EIR amortisation",
    "230100": "Dealer payable",
    "230200": "Insurance premium payable",
    "230300": "GST payable",
    "240100": "Collections suspense",
}


def _gl(w: World, out, rng):
    cfg = w.cfg
    ead, eir = out["EAD"], out["EIR Schedule"]
    mi = w["_month_income"]
    # Loans sold under direct assignment leave the book (EAD, Interest File) from the
    # assignment date, so their later income is not the NBFC's either.
    asg = w["_assigned"].set_index("lan").assignment_date
    a_dt = mi.lan.map(asg)
    mi = mi[~(a_dt.notna() & (pd.to_datetime(mi.as_on_date) >= pd.to_datetime(a_dt)))]
    fy_start = date(cfg.period_start.year if cfg.period_start.month >= 4 else cfg.period_start.year - 1, 4, 1)
    disb, coll = out["Disbursement Report"], out["Collection Report"]
    wo = out["Write-off Register"]
    ins = out["Insurer / Dealer Statements"]
    rows = []
    tape_dates = sorted(ead.as_on_date.unique())
    loans_p = w["_loans"].set_index("lan").product_code
    for T in tape_dates:
        prevT = month_end(add_months(T, -1))
        e = ead[ead.as_on_date == T]
        f = eir[eir.as_on_date == T].assign(product_code=lambda x: x.lan.map(loans_p))
        ytd_inc = mi[(mi.as_on_date >= fy_start) & (mi.as_on_date <= T)]
        ytd_fee = eir[(eir.as_on_date >= fy_start) & (eir.as_on_date <= T)].assign(
            product_code=lambda x: x.lan.map(loans_p))
        for pcode in sorted(e.product_code.unique()):
            ep = e[e.product_code == pcode]
            dm = disb[(disb.product_code == pcode) & (disb.disbursement_date > prevT) & (disb.disbursement_date <= T)]
            cm = coll[(coll.lan.map(loans_p) == pcode) & (coll.receipt_date > prevT) & (coll.receipt_date <= T)]
            wm = wo[(wo.lan.map(loans_p) == pcode) & (wo.write_off_date > prevT) & (wo.write_off_date <= T)]
            inc = mi[(mi.product_code == pcode) & (mi.as_on_date == T)].income.sum()
            rows += [
                ("110100", T, ep.outstanding_principal.sum(), pcode, dm.disbursed_amount.sum(),
                 cm.principal_allocated.sum() + wm.write_off_amount.sum()),
                ("110200", T, ep.accrued_interest.sum(), pcode, None, None),
                ("119100", T, -ep.provision_amount.sum(), pcode, None, None),
                ("250100", T, -f[f.product_code == pcode].unamortised_fee_amount.sum(), pcode, None, None),
                ("410100", T, -ytd_inc[ytd_inc.product_code == pcode].income.sum(), pcode, None, inc),
                ("410200", T, -ytd_fee[ytd_fee.product_code == pcode].eir_amortisation_amount.sum(), pcode, None, None),
            ]
        im = ins[ins.remittance_date > T]
        im = im[im.disbursement_date <= T]
        rows += [
            ("230100", T, -im.dealer_payable_amount.sum(), None, None, None),
            ("230200", T, -im.insurance_amount.sum(), None, None, None),
            ("230300", T, 0.0, None, None, None),
            ("240100", T, 0.0, None, None, None),
        ]
    tb = pd.DataFrame(rows, columns=["gl_code", "as_on_date", "gl_balance", "product_code", "debit_total", "credit_total"])
    tb["gl_balance"] = tb.gl_balance.round(2)
    tb["gl_description"] = tb.gl_code.map(GL)
    tb["dealer_payable_amount"] = np.where(tb.gl_code == "230100", -tb.gl_balance, None)
    tb["gst_amount"] = np.where(tb.gl_code == "230300", -tb.gl_balance, None)
    tb["suspense_amount"] = np.where(tb.gl_code == "240100", tb.gl_balance, None)

    # journals
    hr = w["_hr"]
    makers = hr[(hr.role == "OPS") & (hr.user_status == "ACTIVE")].maker_id.tolist()
    chk = hr[(hr.role == "CHK") & (hr.user_status == "ACTIVE")].maker_id.tolist()
    j = []

    def ts(dt):
        return datetime.combine(dt, time(int(rng.integers(9, 19)), int(rng.integers(0, 60)), int(rng.integers(0, 60))))

    for x in disb.itertuples():
        j.append((ts(x.disbursement_date), x.disbursement_date, "DISBURSEMENT", x.disbursed_amount, "110100", x.lan,
                  f"Disbursement {x.lan}"))
    for x in coll.itertuples():
        j.append((ts(x.receipt_date), x.receipt_date, "RECEIPT", x.receipt_amount, "110100", x.lan,
                  f"Receipt {x.receipt_no}"))
    for x in wo[(wo.write_off_date >= cfg.period_start) & (wo.write_off_date <= cfg.period_end)].itertuples():
        j.append((ts(x.write_off_date), x.write_off_date, "WRITE_OFF", x.write_off_amount, "110100", x.lan,
                  f"Write-off {x.approval_ref}"))
    for T in tape_dates:
        for pcode, v in mi[mi.as_on_date == T].groupby("product_code").income.sum().items():
            day = T if T.weekday() != 6 else T - timedelta(days=1)
            j.append((ts(day), T, "INTEREST_ACCRUAL", round(v, 2), "410100", None, f"Interest accrual {pcode} {T:%b-%Y}"))
    jr = pd.DataFrame(j, columns=["entry_date", "value_date", "transaction_type", "transaction_amount", "gl_code", "lan",
                                  "narration"]).sort_values("entry_date").reset_index(drop=True)
    jr["voucher_no"] = [f"JV{x:%y%m}{i:07d}" for i, x in enumerate(jr.value_date, 1)]
    jr["maker_id"] = rng.choice(makers, len(jr))
    jr["checker_id"] = rng.choice(chk, len(jr))
    return tb, jr


def finalize(out: dict[str, pd.DataFrame], cfg) -> dict[str, pd.DataFrame]:
    """Select exactly the A25 columns for each report, in A25 order, and build
    the Data Extraction Log from the final frames."""
    final = {}
    for rep in spec.report_names():
        if rep == "Data Extraction Log":
            continue
        cols = [c["column"] for c in spec.report_columns(rep)]
        df = out[rep]
        for c in cols:
            if c not in df.columns:
                df[c] = None
        final[rep] = cast_types(rep, df[cols].reset_index(drop=True))
    final["Data Extraction Log"] = cast_types("Data Extraction Log", extraction_log(final, cfg))
    return {r: final[r] for r in spec.report_names()}


def cast_types(rep: str, df: pd.DataFrame) -> pd.DataFrame:
    """Give each column the physical type of its A25 business type."""
    df = df.copy()
    for c in spec.report_columns(rep):
        col, t = c["column"], c["type"]
        if t == "Date":
            df[col] = pd.to_datetime(df[col], errors="coerce")
        elif t in ("Amount", "Rate"):
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
        elif t == "Integer":
            df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
        elif t == "Flag":
            df[col] = df[col].map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v)
                                  ).astype("boolean")
        else:
            df[col] = df[col].map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)
                                  ).astype("object")
    return df


def control_column(rep: str) -> str | None:
    cols = spec.report_columns(rep)
    amt = [c for c in cols if c["type"] == "Amount"]
    req = [c for c in amt if c["required"] in ("Key", "Y")]
    pick = (req or amt)
    return pick[0]["column"] if pick else None


def extraction_log(final: dict[str, pd.DataFrame], cfg) -> pd.DataFrame:
    rows = []
    for rep, df in final.items():
        cc = control_column(rep)
        rows.append({
            "report_name": rep, "as_on_date": cfg.period_end, "run_date": cfg.period_end + timedelta(days=3),
            "query_parameters": f"from={cfg.period_start:%Y-%m-%d};to={cfg.period_end:%Y-%m-%d};branch=ALL",
            "record_count": len(df),
            "control_total_amount": _r2(pd.to_numeric(df[cc], errors="coerce").sum()) if cc else None,
            "extracted_by": "EMP00001",
        })
    return pd.DataFrame(rows)
