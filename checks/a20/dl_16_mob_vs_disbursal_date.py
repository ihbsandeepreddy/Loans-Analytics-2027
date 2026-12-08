"""DL-16 MOB vs Disbursal Date.

Needs a months-on-book field in the EAD. A25 has no MOB column, so the check runs only
when the client's EAD carries one (mapped as ``mob``); otherwise it is *Not run*.
"""

from lekha.checks.raw import DataNotAvailable

REQUIRES = ["ead", "loan_master"]


def run(ctx):
    cols = {r[0] for r in ctx.con.execute("DESCRIBE silver_ead").fetchall()}
    if "mob" not in cols:
        raise DataNotAvailable("the EAD has no months-on-book column (not in A25)")
    return """
    SELECT e.lan AS entity_id, e.tape AS as_on_date,
           mdiff(l.disbursement_date, e.tape) AS expected, e.mob AS actual,
           e.mob - mdiff(l.disbursement_date, e.tape) AS difference
    FROM v_ead e JOIN v_loan l USING (lan)
    WHERE e.mob IS DISTINCT FROM mdiff(l.disbursement_date, e.tape)
    """
