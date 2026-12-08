"""DL-17 MOB Movement Between Tapes.

MOB(current) - MOB(previous) must equal the months between the tapes. Needs a MOB
column, which A25 does not define; *Not run* until the EAD carries one (``mob``).
"""

from lekha.checks.raw import DataNotAvailable

REQUIRES = ["ead"]


def run(ctx):
    cols = {r[0] for r in ctx.con.execute("DESCRIBE silver_ead").fetchall()}
    if "mob" not in cols:
        raise DataNotAvailable("the EAD has no months-on-book column (not in A25)")
    return """
    WITH e AS (SELECT lan, tape, mob, lag(tape) OVER w AS prev_tape, lag(mob) OVER w AS prev_mob
               FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape))
    SELECT lan AS entity_id, tape AS as_on_date, mdiff(prev_tape, tape) AS expected,
           mob - prev_mob AS actual
    FROM e WHERE prev_tape IS NOT NULL AND (mob - prev_mob) IS DISTINCT FROM mdiff(prev_tape, tape)
    """
