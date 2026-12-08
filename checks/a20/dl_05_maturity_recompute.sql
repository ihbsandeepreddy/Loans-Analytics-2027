-- DL-05 Maturity Recompute: maturity = first EMI date + (tenure - 1) months.
-- requires: loan_master
SELECT lan AS entity_id, CAST(first_emi_date + to_months(tenure_months - 1) AS DATE) AS expected,
       maturity_date AS actual,
       days(CAST(first_emi_date + to_months(tenure_months - 1) AS DATE), maturity_date) AS difference,
       _row_no AS source_row_no
FROM v_loan
WHERE first_emi_date IS NOT NULL AND tenure_months IS NOT NULL
  AND maturity_date IS DISTINCT FROM CAST(first_emi_date + to_months(tenure_months - 1) AS DATE)
