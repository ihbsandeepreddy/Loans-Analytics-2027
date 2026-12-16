-- PB-01 Vintage Analysis: cohorts by product and disbursement month. For each cohort and
-- month on book (MOB) the share of the amount disbursed that is over 30 and over 90 DPD or
-- written off. A cohort whose 30+ share at a MOB exceeds the average of earlier cohorts of the
-- same product at that MOB by more than cohort_threshold_pct points is listed (cohorts of
-- min_cohort_loans or more), so spikes can be linked to policy changes, dealers or branches.
-- requires: ead, loan_master
-- param cohort_threshold_pct = 5
-- param min_cohort_loans = 10
WITH l AS (SELECT lan, product_code, strftime(disbursement_date, '%Y-%m') AS cohort, disbursed_amount FROM v_loan WHERE disbursed_amount > 0),
wo AS (SELECT lan, min(write_off_date) AS wo_date FROM silver_write_off_register GROUP BY 1),
e AS (
  SELECT e.lan, mdiff(m.disbursement_date, e.tape) AS mob,
         e.dpd > 30 OR (w.wo_date IS NOT NULL AND w.wo_date <= e.tape) AS d30,
         e.dpd > 90 OR (w.wo_date IS NOT NULL AND w.wo_date <= e.tape) AS d90
  FROM v_ead e JOIN v_loan m USING (lan) LEFT JOIN wo w USING (lan)),
c AS (
  SELECT l.product_code, l.cohort, e.mob, count(DISTINCT l.lan) AS loans, sum(l.disbursed_amount) AS disbursed,
         sum(l.disbursed_amount) FILTER (WHERE e.d30) * 100 / sum(l.disbursed_amount) AS pct30,
         sum(l.disbursed_amount) FILTER (WHERE e.d90) * 100 / sum(l.disbursed_amount) AS pct90
  FROM l JOIN e USING (lan) GROUP BY ALL),
b AS (
  SELECT c.*, (SELECT avg(coalesce(p.pct30, 0)) FROM c p WHERE p.product_code = c.product_code AND p.mob = c.mob
                 AND p.cohort < c.cohort AND p.loans >= {{min_cohort_loans}}) AS base30
  FROM c)
SELECT product_code || '|' || cohort || '|MOB ' || mob AS entity_id, 'cohort' AS entity_type, round(base30, 2) AS expected,
       round(coalesce(pct30, 0), 2) AS actual, round(coalesce(pct30, 0) - base30, 2) AS difference,
       round(coalesce(pct90, 0), 2) AS pct_90_plus, loans, disbursed AS amount_at_risk,
       'cohort delinquency (30+) worse than earlier cohorts at the same month on book' AS reason,
       CASE WHEN coalesce(pct30, 0) - base30 > 2 * {{cohort_threshold_pct}} THEN 'High' ELSE 'Medium' END AS severity
FROM b WHERE loans >= {{min_cohort_loans}} AND base30 IS NOT NULL AND coalesce(pct30, 0) - base30 > {{cohort_threshold_pct}}
