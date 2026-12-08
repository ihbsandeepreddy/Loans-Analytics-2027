-- RR-05 EAD to Trial Balance: per tape and product, principal (GL 110100), interest
-- receivable (110200) and ECL allowance (119100, a credit) must agree to the EAD totals.
-- requires: ead, gl_tb
-- param tolerance_abs = 1
-- param principal_gl = '110100'
-- param interest_gl = '110200'
-- param ecl_gl = '119100'
WITH e AS (
  SELECT tape, product_code, sum(outstanding_principal) AS pos, sum(accrued_interest) AS acc,
         sum(provision_amount) AS prov
  FROM v_ead GROUP BY ALL),
g AS (
  SELECT coalesce(as_on_date, _tape_date) AS tape, product_code,
         sum(gl_balance) FILTER (WHERE gl_code = {{principal_gl}}) AS gl_pos,
         sum(gl_balance) FILTER (WHERE gl_code = {{interest_gl}}) AS gl_acc,
         -sum(gl_balance) FILTER (WHERE gl_code = {{ecl_gl}}) AS gl_prov
  FROM silver_gl_tb GROUP BY ALL),
j AS (SELECT * FROM e FULL JOIN g USING (tape, product_code))
SELECT product_code || '|' || tape AS entity_id, 'product|date' AS entity_type, tape AS as_on_date,
       pos, gl_pos, acc, gl_acc, prov, gl_prov,
       greatest(abs(coalesce(gl_pos, 0) - coalesce(pos, 0)), abs(coalesce(gl_acc, 0) - coalesce(acc, 0)),
                abs(coalesce(gl_prov, 0) - coalesce(prov, 0))) AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN abs(coalesce(gl_pos, 0) - coalesce(pos, 0)) > {{tolerance_abs}} THEN 'principal differs' END,
         CASE WHEN abs(coalesce(gl_acc, 0) - coalesce(acc, 0)) > {{tolerance_abs}} THEN 'interest receivable differs' END,
         CASE WHEN abs(coalesce(gl_prov, 0) - coalesce(prov, 0)) > {{tolerance_abs}} THEN 'ECL differs' END) AS reason
FROM j
WHERE tape IN (SELECT tape FROM v_tapes)
  AND (abs(coalesce(gl_pos, 0) - coalesce(pos, 0)) > {{tolerance_abs}}
       OR abs(coalesce(gl_acc, 0) - coalesce(acc, 0)) > {{tolerance_abs}}
       OR abs(coalesce(gl_prov, 0) - coalesce(prov, 0)) > {{tolerance_abs}})
