-- BR-06 Dealer/DSA Risk: by dealer, loans, disbursed amount, NPA % (by count, latest tape)
-- and early defaults. Dealers with min_loans or more whose NPA % or early-default % is at
-- least npa_multiple times the dealer-sourced average (and two or more such loans) are
-- flagged; both together is High.
-- requires: loan_master, ead
-- param min_loans = 10
-- param npa_multiple = 2
-- param early_default_dpd = 30
-- param early_default_window_months = 3
WITH l AS (SELECT * FROM v_loan WHERE dealer_code IS NOT NULL AND dealer_code <> 'DIRECT'),
npa AS (SELECT lan, npa_flag FROM v_ead WHERE tape = {{as_on_date}}),
ed AS (
  SELECT DISTINCT e.lan FROM v_ead e JOIN l USING (lan)
  WHERE e.dpd > {{early_default_dpd}}
    AND e.tape <= l.disbursement_date + to_months(CAST({{early_default_window_months}} AS INTEGER))),
d AS (
  SELECT l.dealer_code, count(*) AS loans, sum(l.disbursed_amount) AS disbursed,
         count(*) FILTER (WHERE n.npa_flag) AS npa_loans, count(ed.lan) AS early_defaults
  FROM l LEFT JOIN npa n USING (lan) LEFT JOIN ed USING (lan) GROUP BY l.dealer_code),
avg AS (SELECT sum(npa_loans) / nullif(sum(loans), 0) * 100 AS avg_npa_pct,
               sum(early_defaults) / nullif(sum(loans), 0) * 100 AS avg_ed_pct FROM d),
f AS (
  SELECT d.*, avg.*,
         npa_loans >= 2 AND npa_loans / loans * 100 >= {{npa_multiple}} * avg_npa_pct AS high_npa,
         early_defaults >= 2 AND early_defaults / loans * 100 >= {{npa_multiple}} * avg_ed_pct AS high_ed
  FROM d, avg)
SELECT dealer_code AS entity_id, 'dealer' AS entity_type, loans, npa_loans, early_defaults,
       round(npa_loans / loans * 100, 2) AS npa_pct, round(avg_npa_pct, 2) AS avg_npa_pct,
       round(early_defaults / loans * 100, 2) AS early_default_pct, round(avg_ed_pct, 2) AS avg_early_default_pct,
       disbursed AS amount_at_risk,
       concat_ws('; ', CASE WHEN high_npa THEN 'NPA rate well above average' END,
                       CASE WHEN high_ed THEN 'early-default rate well above average' END) AS reason,
       CASE WHEN high_npa AND high_ed THEN 'High' ELSE 'Medium' END AS severity
FROM f
WHERE loans >= {{min_loans}} AND (high_npa OR high_ed)
