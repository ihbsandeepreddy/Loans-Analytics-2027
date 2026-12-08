-- CT-05 Trend Analysis: by product and month, disbursement, EAD, interest income, yield and
-- NPA %. Month-on-month swings above swing_threshold_pct (on a base of at least min_base
-- loans) are listed for analytical review.
-- requires: ead
-- param swing_threshold_pct = 50
-- param min_base = 20
WITH e AS (
  SELECT product_code, tape, count(*) AS loans, sum(ead_amount) AS ead, sum(outstanding_principal) AS pos,
         count(*) FILTER (WHERE npa_flag) * 100.0 / count(*) AS npa_pct
  FROM v_ead GROUP BY ALL),
d AS (
  SELECT product_code, last_day(disbursement_date) AS tape, sum(disbursed_amount) AS disbursed
  FROM v_loan GROUP BY ALL),
i AS (
  SELECT product_code, tape, sum(interest_income) AS interest FROM v_int GROUP BY ALL),
m AS (
  SELECT e.product_code, e.tape, e.loans, e.ead, e.npa_pct, coalesce(d.disbursed, 0) AS disbursed, i.interest,
         i.interest / nullif(e.pos, 0) * 1200 AS yield_pct
  FROM e LEFT JOIN d USING (product_code, tape) LEFT JOIN i USING (product_code, tape)),
u AS (
  SELECT product_code, tape, loans, metric, v,
         lag(v) OVER (PARTITION BY product_code, metric ORDER BY tape) AS prev,
         lag(loans) OVER (PARTITION BY product_code, metric ORDER BY tape) AS prev_loans
  FROM (UNPIVOT (SELECT product_code, tape, loans, CAST(ead AS DOUBLE) AS ead, CAST(disbursed AS DOUBLE) AS disbursed,
                        CAST(interest AS DOUBLE) AS interest, CAST(yield_pct AS DOUBLE) AS yield_pct,
                        CAST(npa_pct AS DOUBLE) AS npa_pct FROM m)
        ON ead, disbursed, interest, yield_pct, npa_pct INTO NAME metric VALUE v))
SELECT product_code || '|' || metric || '|' || strftime(tape, '%Y-%m') AS entity_id, 'segment' AS entity_type,
       product_code, metric, tape AS as_on_date, prev AS expected, v AS actual, v - prev AS difference,
       round((v - prev) / abs(prev) * 100, 1) AS swing_pct, 'month-on-month swing above threshold' AS reason,
       'Low' AS severity
FROM u
WHERE prev IS NOT NULL AND prev <> 0 AND prev_loans >= {{min_base}} AND loans >= {{min_base}}
  AND abs((v - prev) / prev * 100) > {{swing_threshold_pct}}
