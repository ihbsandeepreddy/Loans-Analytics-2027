-- AC-05 EMI Recompute: EMI = PMT(ROI/12, tenure, principal) on a reducing balance. A
-- difference above tolerance_abs is an exception; above tolerance_pct of the EMI it is High.
-- requires: loan_master
WITH l AS (SELECT *, round(pmt(roi_pct, tenure_months, disbursed_amount), 2) AS emi_calc FROM v_loan)
SELECT lan AS entity_id, emi_calc AS expected, emi_amount AS actual,
       emi_amount - emi_calc AS difference, disbursed_amount AS amount_at_risk,
       product_code, roi_pct, tenure_months, _row_no AS source_row_no,
       CASE WHEN abs(emi_amount - emi_calc) > emi_calc * {{tolerance_pct}} / 100 THEN 'High' ELSE 'Medium' END
         AS severity
FROM l
WHERE emi_calc IS NOT NULL AND abs(emi_amount - emi_calc) > {{tolerance_abs}}
