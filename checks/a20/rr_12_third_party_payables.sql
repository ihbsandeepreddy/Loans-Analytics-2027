-- RR-12 Third-party Payables: insurance premium collected on behalf of insurers must be
-- remitted; list the unremitted balance per LAN with its age.
-- requires: insurer_dealer_statements
-- param tolerance_abs = 1
SELECT lan AS entity_id, insurance_amount AS expected, coalesce(insurance_remitted_amount, 0) AS actual,
       insurance_amount - coalesce(insurance_remitted_amount, 0) AS difference,
       insurance_amount - coalesce(insurance_remitted_amount, 0) AS amount_at_risk,
       dealer_code, remittance_date,
       'insurance premium not remitted' AS reason, _row_no AS source_row_no
FROM silver_insurer_dealer_statements
WHERE insurance_amount - coalesce(insurance_remitted_amount, 0) > {{tolerance_abs}}
