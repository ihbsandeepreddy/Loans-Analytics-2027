"""DCI-05 Sequence Gaps.

LANs are numbered in series (product + branch prefix, then a running number). List the
numbers missing from each series up to its highest number, using the Loan Master and the
Disbursement Report together. The auditor clears gaps for cancelled or rejected
applications and asks for support for the rest.
"""

REQUIRES = ["loan_master"]
PARAMS = {"prefix_length": 5}


def run(ctx):
    return """
    WITH l AS (
      SELECT DISTINCT lan FROM silver_loan_master WHERE lan IS NOT NULL
      UNION SELECT DISTINCT lan FROM silver_disbursement_report WHERE lan IS NOT NULL),
    s AS (
      SELECT left(lan, {{prefix_length}}) AS series,
             TRY_CAST(substr(lan, {{prefix_length}} + 1) AS BIGINT) AS n,
             length(lan) - {{prefix_length}} AS width
      FROM l WHERE regexp_full_match(substr(lan, {{prefix_length}} + 1), '[0-9]+')),
    r AS (SELECT series, max(n) AS hi, max(width) AS width FROM s GROUP BY series),
    g AS (SELECT r.series, r.width, x.n FROM r, LATERAL (SELECT range AS n FROM range(1, r.hi + 1)) x)
    SELECT g.series || lpad(CAST(g.n AS VARCHAR), CAST(g.width AS INTEGER), '0') AS entity_id, g.series,
           'number missing from the LAN series' AS reason
    FROM g ANTI JOIN s ON s.series = g.series AND s.n = g.n
    """
