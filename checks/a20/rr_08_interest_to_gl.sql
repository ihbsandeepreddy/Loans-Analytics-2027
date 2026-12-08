-- RR-08 Interest to GL: the month's interest income per product (Interest File, plus
-- closure-month income in the Closed Loan List and Repossession Register) must agree to
-- the month's credits on the interest income GL.
-- requires: interest_file, gl_tb
-- param tolerance_abs = 1
-- param income_gl = '410100'
WITH t AS (SELECT tape, last_day(tape - INTERVAL 1 MONTH) AS m0 FROM v_tapes),
l AS (SELECT lan, product_code FROM v_loan),
inc AS (
  SELECT i.tape, coalesce(i.product_code, l.product_code) AS product_code, i.interest_income AS amt
  FROM v_int i LEFT JOIN l USING (lan)
  UNION ALL
  SELECT t.tape, l.product_code, c.interest_income
  FROM silver_closed_loan_list c JOIN l USING (lan) JOIN t ON c.closure_date > t.m0 AND c.closure_date <= t.tape
  UNION ALL
  SELECT t.tape, l.product_code, r.interest_income
  FROM silver_repossession_register r JOIN l USING (lan) JOIN t ON r.closure_date > t.m0 AND r.closure_date <= t.tape),
f AS (SELECT tape, product_code, sum(amt) AS income FROM inc GROUP BY ALL),
g AS (SELECT coalesce(as_on_date, _tape_date) AS tape, product_code, sum(abs(credit_total)) AS gl_credit
      FROM silver_gl_tb WHERE gl_code = {{income_gl}} GROUP BY ALL)
SELECT product_code || '|' || tape AS entity_id, 'product|date' AS entity_type, tape AS as_on_date,
       f.income AS expected, g.gl_credit AS actual, g.gl_credit - f.income AS difference,
       abs(coalesce(g.gl_credit, 0) - coalesce(f.income, 0)) AS amount_at_risk
FROM f FULL JOIN g USING (tape, product_code)
WHERE tape IN (SELECT tape FROM v_tapes)
  AND abs(coalesce(g.gl_credit, 0) - coalesce(f.income, 0)) > {{tolerance_abs}}
