-- AC-08 Upfront Fees: processing fee above the product rate x sanction (or fee_rates).
-- Fees that form part of the EIR must be deferred (EI group); the GL deferral is agreed in
-- RR-05.
-- requires: loan_master, product_master_rate_grid
-- param tolerance_abs = 1
WITH l AS (
  SELECT l.*, round(l.sanction_amount *
           coalesce(TRY_CAST({{fee_rates}}[l.product_code] AS DECIMAL(9,4)), p.processing_fee_pct) / 100, 2)
           AS fee_policy
  FROM v_loan l JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, fee_policy AS expected, processing_fee AS actual,
       processing_fee - fee_policy AS difference, sanction_amount AS amount_at_risk,
       _row_no AS source_row_no
FROM l WHERE processing_fee > fee_policy + {{tolerance_abs}}
