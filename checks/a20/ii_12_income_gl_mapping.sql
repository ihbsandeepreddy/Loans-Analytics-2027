-- II-12 Income GL Mapping: every product earning interest in the Interest File needs an
-- interest income GL line for the month, and income GL lines need a product with
-- interest in the Interest File.
-- requires: interest_file, gl_tb
-- param income_gl = '410100'
WITH i AS (SELECT i.tape, coalesce(i.product_code, l.product_code) AS product_code, sum(i.interest_income) AS income
           FROM v_int i LEFT JOIN v_loan l USING (lan) GROUP BY ALL HAVING sum(i.interest_income) <> 0),
g AS (SELECT coalesce(as_on_date, _tape_date) AS tape, product_code, sum(credit_total) AS credit
      FROM silver_gl_tb WHERE gl_code = {{income_gl}} GROUP BY ALL)
SELECT coalesce(i.product_code, g.product_code, '(blank)') || '|' || coalesce(i.tape, g.tape) AS entity_id,
       'product|date' AS entity_type, coalesce(i.tape, g.tape) AS as_on_date, i.income AS expected,
       g.credit AS actual, coalesce(i.income, g.credit) AS amount_at_risk,
       CASE WHEN g.tape IS NULL THEN 'interest income with no GL line for the product'
            ELSE 'GL income line with no product interest' END AS reason
FROM i FULL JOIN g USING (tape, product_code)
WHERE coalesce(i.tape, g.tape) IN (SELECT tape FROM v_tapes) AND (i.tape IS NULL OR g.tape IS NULL)
