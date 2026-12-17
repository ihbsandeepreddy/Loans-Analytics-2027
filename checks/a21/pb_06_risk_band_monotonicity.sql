-- PB-06 Risk-band Monotonicity: share of loans over 90 DPD (or written off) by bureau score,
-- FOIR and LTV band. Riskier bands should default more; a band that defaults less than the
-- next safer band (both with min_band_loans loans or more) is listed, so data quality and
-- credit-policy deviations can be checked.
-- requires: loan_master, ead
-- param min_band_loans = 20
WITH bad AS (SELECT DISTINCT lan FROM v_ead WHERE dpd > 90 UNION SELECT lan FROM silver_write_off_register),
l AS (
  SELECT m.lan, m.lan IN (SELECT lan FROM bad) AS bad,
         CASE WHEN m.bureau_score < 650 THEN 1 WHEN m.bureau_score < 700 THEN 2 WHEN m.bureau_score < 750 THEN 3 WHEN m.bureau_score IS NOT NULL THEN 4 END AS bureau,
         CASE WHEN m.foir_pct >= 50 THEN 1 WHEN m.foir_pct >= 40 THEN 2 WHEN m.foir_pct >= 30 THEN 3 WHEN m.foir_pct IS NOT NULL THEN 4 END AS foir,
         CASE WHEN m.asset_cost > 0 THEN CASE WHEN m.disbursed_amount / m.asset_cost >= 0.9 THEN 1 WHEN m.disbursed_amount / m.asset_cost >= 0.8 THEN 2
                                              WHEN m.disbursed_amount / m.asset_cost >= 0.6 THEN 3 ELSE 4 END END AS ltv
  FROM v_loan m WHERE m.disbursement_date <= {{as_on_date}}),
u AS (UNPIVOT l ON bureau, foir, ltv INTO NAME variable VALUE band),
g AS (SELECT variable, band, count(*) AS n, avg(bad::INT) * 100 AS bad_pct FROM u WHERE band IS NOT NULL GROUP BY ALL),
nm AS (SELECT * FROM (VALUES ('bureau', 1, '<650'), ('bureau', 2, '650-699'), ('bureau', 3, '700-749'), ('bureau', 4, '750+'),
                              ('foir', 1, '50+'), ('foir', 2, '40-50'), ('foir', 3, '30-40'), ('foir', 4, '<30'),
                              ('ltv', 1, '90+'), ('ltv', 2, '80-90'), ('ltv', 3, '60-80'), ('ltv', 4, '<60')) v(variable, band, label))
SELECT g.variable || '|' || a.label AS entity_id, 'segment' AS entity_type, round(s.bad_pct, 2) AS expected, round(g.bad_pct, 2) AS actual,
       round(g.bad_pct - s.bad_pct, 2) AS difference, g.n AS loans, b.label AS safer_band,
       'riskier band defaults less than the next safer band: check data quality and policy deviations' AS reason, 'Low' AS severity
FROM g JOIN g s ON s.variable = g.variable AND s.band = g.band + 1
JOIN nm a ON a.variable = g.variable AND a.band = g.band JOIN nm b ON b.variable = s.variable AND b.band = s.band
WHERE g.n >= {{min_band_loans}} AND s.n >= {{min_band_loans}} AND g.bad_pct < s.bad_pct
