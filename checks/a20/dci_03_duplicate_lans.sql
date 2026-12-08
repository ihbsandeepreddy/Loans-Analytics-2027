-- DCI-03 Duplicate LANs: the same key twice within a report (Loan Master, Disbursement
-- Report by tranche, Customer Master, and per tape in the EAD and Interest File).
-- Duplicates with different amounts or dates are High.
-- requires: loan_master
WITH d AS (
  SELECT 'loan_master' AS source_report, lan AS entity_id, 'lan' AS entity_type,
         NULL::DATE AS as_on_date, count(*) AS occurrences,
         count(DISTINCT disbursed_amount) AS amounts, count(DISTINCT disbursement_date) AS dates,
         max(disbursed_amount) AS amount_at_risk
  FROM silver_loan_master WHERE lan IS NOT NULL GROUP BY lan HAVING count(*) > 1
  UNION ALL
  SELECT 'disbursement_report', lan, 'lan', NULL, count(*),
         count(DISTINCT disbursed_amount), count(DISTINCT disbursement_date), max(disbursed_amount)
  FROM silver_disbursement_report WHERE lan IS NOT NULL
  GROUP BY lan, tranche_no HAVING count(*) > 1
  UNION ALL
  SELECT 'customer_master', customer_id, 'customer', NULL, count(*), 1, 1, NULL
  FROM silver_customer_master WHERE customer_id IS NOT NULL GROUP BY customer_id HAVING count(*) > 1
  UNION ALL
  SELECT 'ead', lan, 'lan', tape, count(*), count(DISTINCT outstanding_principal),
         count(DISTINCT disbursement_date), max(outstanding_principal)
  FROM v_ead GROUP BY lan, tape HAVING count(*) > 1
  UNION ALL
  SELECT 'interest_file', lan, 'lan', tape, count(*), count(DISTINCT interest_income), 1,
         max(interest_income)
  FROM v_int GROUP BY lan, tape HAVING count(*) > 1
)
SELECT *, CASE WHEN amounts > 1 OR dates > 1 THEN 'High' ELSE 'Medium' END AS severity
FROM d
