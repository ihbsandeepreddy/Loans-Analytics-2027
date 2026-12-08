"""AC-16 Covered + Uncovered vs GBV.

Needs covered and uncovered exposure and gross book value per LAN, which A25 does not
define (covered_amount, uncovered_amount, gross_book_value). *Not run* until the EAD
carries them.
"""

from lekha.checks.raw import DataNotAvailable

REQUIRES = ["ead"]
PARAMS = {"tolerance_abs": 1.0}


def run(ctx):
    cols = {r[0] for r in ctx.con.execute("DESCRIBE silver_ead").fetchall()}
    need = {"covered_amount", "uncovered_amount", "gross_book_value"}
    if not need <= cols:
        raise DataNotAvailable("the EAD has no covered / uncovered / GBV columns (not in A25)")
    return """
    SELECT lan AS entity_id, tape AS as_on_date, gross_book_value AS expected,
           covered_amount + uncovered_amount AS actual,
           covered_amount + uncovered_amount - gross_book_value AS difference
    FROM v_ead
    WHERE abs(covered_amount + uncovered_amount - gross_book_value) > {{tolerance_abs}}
    """
