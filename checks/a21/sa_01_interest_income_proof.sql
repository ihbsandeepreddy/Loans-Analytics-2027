-- SA-01 Interest Income Proof (SA 520 substantive analytical procedure): for the latest month,
-- expected interest per product (and per branch within it) = average of opening and closing principal x ROI
-- x days in the month / 365. Segments whose booked income (Interest File) differs from the
-- expectation by more than threshold_pct are listed (a branch only when it is also above
-- branch_min_principal_pct of the product's book, so small branches do not swamp the list);
-- the month's total income in the Interest
-- File is also agreed to the interest income credited in the trial balance (GL 410100).
-- requires: ead, interest_file
-- param threshold_pct = 5
-- param tolerance_abs = 1000
-- param branch_threshold_pct = 25
-- param branch_min_principal_pct = 10
-- param interest_income_gl = '410100'
WITH e AS (
  SELECT e.lan, e.product_code, e.branch_code, e.roi_pct,
         (coalesce(e.opening_principal, e.outstanding_principal) + e.outstanding_principal) / 2 AS avg_pos
  FROM v_ead e WHERE e.tape = {{as_on_date}} AND NOT coalesce(e.npa_flag, false)),
i AS (SELECT lan, interest_income FROM v_int WHERE tape = {{as_on_date}}),
b AS (
  SELECT product_code, branch_code, sum(avg_pos) AS pos,
         sum(avg_pos * roi_pct / 100 * day({{as_on_date}}) / 365) AS expected, sum(i.interest_income) AS booked
  FROM e JOIN i USING (lan) GROUP BY ALL),
g AS (
  SELECT product_code AS seg, sum(pos) AS pos, sum(expected) AS expected, sum(booked) AS booked, {{threshold_pct}} AS thr
  FROM b GROUP BY 1
  UNION ALL
  SELECT product_code || '|' || branch_code, pos, expected, booked, {{branch_threshold_pct}}
  FROM (SELECT *, sum(pos) OVER (PARTITION BY product_code) AS product_pos FROM b)
  WHERE pos >= {{branch_min_principal_pct}} / 100 * product_pos),
tb AS (
  SELECT sum(credit_total) AS gl FROM silver_gl_tb
  WHERE CAST(gl_code AS VARCHAR) = {{interest_income_gl}} AND coalesce(as_on_date, _tape_date) = {{as_on_date}}),
tot AS (SELECT sum(interest_income) AS booked FROM v_int WHERE tape = {{as_on_date}})
SELECT seg AS entity_id, 'segment' AS entity_type, round(expected, 2) AS expected, booked AS actual,
       round(booked - expected, 2) AS difference, pos AS amount_at_risk,
       round((booked - expected) * 100 / nullif(expected, 0), 2) AS difference_pct,
       'interest income outside the expectation for the segment (avg principal x ROI)' AS reason,
       CASE WHEN abs(booked - expected) > expected * 2 * thr / 100 THEN 'High' ELSE 'Medium' END AS severity
FROM g WHERE abs(booked - expected) > greatest(expected * thr / 100, {{tolerance_abs}})
UNION ALL
SELECT 'Interest income vs trial balance', 'gl_account', tot.booked, tb.gl, tb.gl - tot.booked, abs(tb.gl - tot.booked),
       round((tb.gl - tot.booked) * 100 / nullif(tot.booked, 0), 2),
       'interest income in the Interest File does not agree to the trial balance credits for the month', 'High'
FROM tot, tb WHERE tb.gl IS NOT NULL AND abs(tb.gl - tot.booked) > greatest(tot.booked * {{threshold_pct}} / 100, {{tolerance_abs}})
