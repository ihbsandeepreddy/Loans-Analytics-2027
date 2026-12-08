"""NP-06 NPA Income Reversal.

IRACP: when a loan turns NPA, the interest receivable at the NPA date is reversed
(interest_reversed = opening accrued interest in the month it turns NPA) and afterwards
income is recognised only on receipt (interest income = interest collected, accrued
interest 0). Ind AS Stage 3 income on the net carrying amount is reviewed with the EC
group.
"""

REQUIRES = ["interest_file", "ead"]
PARAMS = {"tolerance_abs": 1.0}


def run(ctx):
    return """
    WITH e AS (SELECT lan, tape, npa_flag, lag(npa_flag) OVER (PARTITION BY lan ORDER BY tape) AS prev_npa
               FROM v_ead)
    SELECT i.lan AS entity_id, i.tape AS as_on_date, i.interest_collected AS expected,
           i.interest_income AS actual, i.interest_income - i.interest_collected AS difference,
           i.interest_reversed, i.opening_accrued_interest, i.accrued_interest,
           i.interest_income AS amount_at_risk,
           concat_ws('; ',
             CASE WHEN i.interest_income > i.interest_collected + {{tolerance_abs}} THEN 'income above interest collected' END,
             CASE WHEN coalesce(i.accrued_interest, 0) > {{tolerance_abs}} THEN 'interest still accrued on NPA' END,
             CASE WHEN e.prev_npa = FALSE AND abs(coalesce(i.interest_reversed, 0) - coalesce(i.opening_accrued_interest, 0)) > {{tolerance_abs}}
                  THEN 'receivable not reversed at NPA' END) AS reason,
           i._row_no AS source_row_no
    FROM v_int i JOIN e USING (lan, tape)
    WHERE e.npa_flag
      AND (i.interest_income > i.interest_collected + {{tolerance_abs}}
           OR coalesce(i.accrued_interest, 0) > {{tolerance_abs}}
           OR (e.prev_npa = FALSE AND abs(coalesce(i.interest_reversed, 0) - coalesce(i.opening_accrued_interest, 0)) > {{tolerance_abs}}))
    """
