-- PB-05 Portfolio Drift: loans disbursed in the period against loans disbursed before it,
-- compared with the Population Stability Index on bureau score, FOIR, ticket size, LTV,
-- tenure, state and new-to-credit share. Each variable is listed with its PSI; above
-- psi_significant (0.25) is High (check the credit policy and ECL model were reassessed),
-- above 0.1 Medium.
-- requires: loan_master, customer_master
-- param psi_significant = 0.25
WITH l AS (
  SELECT m.lan, m.disbursement_date >= {{period_start}} AS new,
         CASE WHEN m.bureau_score IS NULL OR m.bureau_score < 300 THEN 'NTC/none' WHEN m.bureau_score < 650 THEN '<650'
              WHEN m.bureau_score < 700 THEN '650-699' WHEN m.bureau_score < 750 THEN '700-749' ELSE '750+' END AS bureau,
         CASE WHEN m.foir_pct IS NULL THEN 'n/a' WHEN m.foir_pct < 30 THEN '<30' WHEN m.foir_pct < 40 THEN '30-40'
              WHEN m.foir_pct < 50 THEN '40-50' ELSE '50+' END AS foir,
         CASE WHEN m.disbursed_amount < 100000 THEN '<1L' WHEN m.disbursed_amount < 500000 THEN '1-5L'
              WHEN m.disbursed_amount < 2500000 THEN '5-25L' ELSE '25L+' END AS ticket,
         CASE WHEN m.asset_cost IS NULL OR m.asset_cost = 0 THEN 'n/a' WHEN m.disbursed_amount / m.asset_cost < 0.6 THEN '<60'
              WHEN m.disbursed_amount / m.asset_cost < 0.8 THEN '60-80' WHEN m.disbursed_amount / m.asset_cost < 0.9 THEN '80-90' ELSE '90+' END AS ltv,
         CASE WHEN m.tenure_months <= 12 THEN '<=12' WHEN m.tenure_months <= 36 THEN '13-36' WHEN m.tenure_months <= 84 THEN '37-84' ELSE '85+' END AS tenure,
         coalesce(c.state, 'n/a') AS state
  FROM v_loan m LEFT JOIN v_customer c USING (customer_id) WHERE m.disbursement_date <= {{period_end}}),
u AS (UNPIVOT l ON bureau, foir, ticket, ltv, tenure, state INTO NAME variable VALUE band),
d AS (
  SELECT variable, band, count(*) FILTER (WHERE new) AS n_new, count(*) FILTER (WHERE NOT new) AS n_old FROM u GROUP BY ALL),
p AS (
  SELECT variable, band, greatest(n_new / sum(n_new) OVER (PARTITION BY variable), 0.0001) AS pn,
         greatest(n_old / sum(n_old) OVER (PARTITION BY variable), 0.0001) AS po,
         sum(n_new) OVER (PARTITION BY variable) AS total_new, sum(n_old) OVER (PARTITION BY variable) AS total_old
  FROM d),
s AS (SELECT variable, sum((pn - po) * ln(pn / po)) AS psi, any_value(total_new) AS new_loans, any_value(total_old) AS base_loans,
             arg_max(band, abs(pn - po)) AS biggest_shift FROM p GROUP BY 1)
SELECT variable AS entity_id, 'segment' AS entity_type, {{psi_significant}} AS expected, round(psi, 4) AS actual,
       new_loans, base_loans, biggest_shift,
       CASE WHEN psi > {{psi_significant}} THEN 'significant shift in new lending: check the credit policy and ECL model were reassessed'
            WHEN psi > 0.1 THEN 'moderate shift in new lending against the base book'
            ELSE 'new lending stable against the base book (PSI)' END AS reason,
       CASE WHEN psi > {{psi_significant}} THEN 'High' WHEN psi > 0.1 THEN 'Medium' ELSE 'Low' END AS severity
FROM s WHERE new_loans > 0 AND base_loans > 0
