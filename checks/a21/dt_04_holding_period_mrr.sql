-- DT-04 Holding Period and MRR (RBI Transfer of Loan Exposures Directions, 2021): months on
-- book at transfer below the minimum holding period (min_holding_short_months for loans of up
-- to two years' tenure, min_holding_long_months otherwise), and retained share below the MRR
-- (mrr_short_pct for loans of up to 24 months, mrr_long_pct otherwise) where an MRR applies.
-- requires: assignment_register, loan_master
-- param min_holding_short_months = 3
-- param min_holding_long_months = 6
-- param mrr_short_pct = 5
-- param mrr_long_pct = 10
WITH x AS (
  SELECT r.lan, r.pool_id, r.assignment_type, r.assignment_date, r.retained_pct, r._row_no, m.disbursement_date, m.tenure_months,
         date_diff('day', m.disbursement_date, r.assignment_date) / 30.4375 AS mob,
         CASE WHEN m.tenure_months <= 24 THEN {{min_holding_short_months}} ELSE {{min_holding_long_months}} END AS mhp,
         CASE WHEN m.tenure_months <= 24 THEN {{mrr_short_pct}} ELSE {{mrr_long_pct}} END AS mrr
  FROM silver_assignment_register r JOIN v_loan m USING (lan))
SELECT lan AS entity_id, pool_id, assignment_date, round(mob, 1) AS mob_at_transfer, mhp AS expected,
       CASE WHEN mob < mhp THEN round(mob, 1) ELSE retained_pct END AS actual,
       array_to_string(list_filter([
         CASE WHEN mob < mhp THEN 'transferred after ' || round(mob, 1) || ' months, before the minimum holding period of ' || mhp END,
         CASE WHEN upper(assignment_type) NOT LIKE 'ARC%' AND coalesce(retained_pct, 0) < mrr THEN 'retained share below the MRR of ' || mrr || '%' END],
         lambda v: v IS NOT NULL), '; ') AS reason,
       'High' AS severity, _row_no AS source_row_no
FROM x WHERE mob < mhp OR (upper(assignment_type) NOT LIKE 'ARC%' AND coalesce(retained_pct, 0) < mrr)
