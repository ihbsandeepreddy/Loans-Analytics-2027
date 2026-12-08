-- DCI-10 Repayment Schedule: scheduled principal must sum to the disbursed amount, the
-- number of instalments must equal tenure, and the EMI must be constant except the last.
-- requires: repayment_schedule, loan_master
-- param tolerance_abs = 1
WITH s AS (
  SELECT lan, count(*) AS instalments, sum(principal_due) AS principal_total,
         count(DISTINCT emi_amount) FILTER (WHERE instalment_no < max_no) AS emi_values
  FROM (SELECT *, max(instalment_no) OVER (PARTITION BY lan) AS max_no FROM silver_repayment_schedule)
  GROUP BY lan)
SELECT s.lan AS entity_id, l.disbursed_amount AS expected, s.principal_total AS actual,
       s.principal_total - l.disbursed_amount AS difference, l.tenure_months,
       s.instalments, s.emi_values, l.disbursed_amount AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN abs(s.principal_total - l.disbursed_amount) > {{tolerance_abs}}
              THEN 'scheduled principal differs from disbursed' END,
         CASE WHEN s.instalments <> l.tenure_months THEN 'instalments differ from tenure' END,
         CASE WHEN s.emi_values > 1 THEN 'EMI not constant' END) AS reason
FROM s JOIN v_loan l USING (lan)
WHERE abs(s.principal_total - l.disbursed_amount) > {{tolerance_abs}}
   OR s.instalments <> l.tenure_months OR s.emi_values > 1
