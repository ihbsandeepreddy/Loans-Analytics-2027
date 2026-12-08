-- DCI-07 Zero/Negative Values: zero or negative amounts, ROI of 0 or above the product
-- cap, tenure 0, EMI 0 on an active loan, negative outstanding in the EAD.
-- requires: loan_master
-- param roi_cap_pct = 36
WITH lm AS (
  SELECT l.*, coalesce(p.max_roi_pct, {{roi_cap_pct}}) AS cap
  FROM v_loan l LEFT JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, 'loan_master' AS source_report, disbursed_amount AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN disbursed_amount <= 0 THEN 'disbursed amount <= 0' END,
         CASE WHEN sanction_amount <= 0 THEN 'sanction amount <= 0' END,
         CASE WHEN roi_pct <= 0 THEN 'ROI <= 0' END,
         CASE WHEN roi_pct > cap THEN 'ROI above product cap ' || cap END,
         CASE WHEN tenure_months <= 0 THEN 'tenure <= 0' END,
         CASE WHEN emi_amount <= 0 AND loan_status = 'ACTIVE' THEN 'EMI <= 0 on active loan' END)
         AS reason,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM lm
WHERE disbursed_amount <= 0 OR sanction_amount <= 0 OR roi_pct <= 0 OR roi_pct > cap
   OR tenure_months <= 0 OR (emi_amount <= 0 AND loan_status = 'ACTIVE')
UNION ALL
SELECT lan, 'ead', abs(outstanding_principal), 'negative outstanding principal', _row_no, _load_id
FROM v_ead WHERE outstanding_principal < 0 OR ead_amount < 0
