-- DCI-12 KYC Completeness: KYC completed after disbursement, PAN or CKYC number missing,
-- periodic KYC updation overdue for the risk category (years by HIGH / MEDIUM / LOW).
-- requires: customer_master, loan_master
WITH c AS (
  SELECT c.*, coalesce(c.last_kyc_update_date, c.kyc_date) AS last_kyc,
         CASE upper(c.risk_category) WHEN 'HIGH' THEN {{kyc_update_years}}['high']
              WHEN 'MEDIUM' THEN {{kyc_update_years}}['medium']
              ELSE {{kyc_update_years}}['low'] END AS update_years
  FROM v_customer c)
SELECT l.lan AS entity_id, l.customer_id, c.kyc_date, l.disbursement_date, c.risk_category,
       concat_ws('; ',
         CASE WHEN c.customer_id IS NULL THEN 'customer not in Customer Master' END,
         CASE WHEN c.kyc_date > l.disbursement_date THEN 'KYC completed after disbursement' END,
         CASE WHEN c.kyc_date IS NULL AND c.customer_id IS NOT NULL THEN 'KYC date missing' END,
         CASE WHEN c.pan IS NULL AND c.customer_id IS NOT NULL THEN 'PAN missing' END,
         CASE WHEN c.ckyc_no IS NULL AND c.customer_id IS NOT NULL THEN 'CKYC number missing' END,
         CASE WHEN l.loan_status = 'ACTIVE' AND
                   c.last_kyc + to_years(CAST(c.update_years AS INTEGER)) < {{period_end}}
              THEN 'periodic KYC update overdue' END) AS reason,
       CASE WHEN c.customer_id IS NULL OR c.kyc_date > l.disbursement_date OR c.kyc_date IS NULL
                 OR c.pan IS NULL OR c.ckyc_no IS NULL THEN 'High' ELSE 'Low' END AS severity
FROM v_loan l LEFT JOIN c USING (customer_id)
WHERE c.customer_id IS NULL OR c.kyc_date > l.disbursement_date OR c.kyc_date IS NULL
   OR c.pan IS NULL OR c.ckyc_no IS NULL
   OR (l.loan_status = 'ACTIVE' AND
       c.last_kyc + to_years(CAST(c.update_years AS INTEGER)) < {{period_end}})
