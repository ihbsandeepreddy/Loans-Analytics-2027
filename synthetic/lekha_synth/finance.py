"""Loan maths used by the simulator: EMI, schedules, XIRR, EIR."""
from __future__ import annotations

from datetime import date

import numpy as np

from .calendar_util import add_months


def pmt(annual_rate_pct: float, n: int, principal: float) -> float:
    r = annual_rate_pct / 1200.0
    if r == 0:
        return principal / n
    return principal * r / (1 - (1 + r) ** -n)


def schedule(principal: float, annual_rate_pct: float, n: int, first_due: date, emi: float | None = None):
    """Reducing-balance schedule. EMI is constant (rounded to paise) and the
    last instalment absorbs rounding so scheduled principal sums to principal."""
    r = annual_rate_pct / 1200.0
    emi = round(pmt(annual_rate_pct, n, principal), 2) if emi is None else emi
    bal = principal
    due, prin, intr, inst = [], [], [], []
    for k in range(n):
        i = round(bal * r, 2)
        p = round(emi - i, 2)
        if k == n - 1:
            p = round(bal, 2)
        bal = round(bal - p, 2)
        due.append(add_months(first_due, k))
        prin.append(p)
        intr.append(i)
        inst.append(round(p + i, 2))
    return due, np.array(prin), np.array(intr), np.array(inst), emi


def xnpv(rate: float, flows, dates) -> float:
    t0 = dates[0]
    return sum(cf / (1 + rate) ** ((d - t0).days / 365.0) for cf, d in zip(flows, dates))


def xirr(flows, dates, lo: float = -0.99, hi: float = 10.0) -> float:
    """Annual effective XIRR by bisection (robust, no scipy)."""
    f_lo, f_hi = xnpv(lo, flows, dates), xnpv(hi, flows, dates)
    if f_lo * f_hi > 0:
        return float("nan")
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = xnpv(mid, flows, dates)
        if abs(f_mid) < 1e-7:
            break
        if f_lo * f_mid < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def monthly_irr(amount0: float, payments) -> float:
    """Monthly IRR r such that amount0 = sum(payments[k] / (1+r)^(k+1))."""
    pay = np.asarray(payments, dtype=float)
    k = np.arange(1, len(pay) + 1)
    lo, hi = -0.5, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        v = float(np.sum(pay / (1 + mid) ** k)) - amount0
        if v > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
