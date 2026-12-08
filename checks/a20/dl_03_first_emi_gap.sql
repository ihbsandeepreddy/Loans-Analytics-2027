-- DL-03 First EMI Gap: first EMI on or before disbursement (High), or a gap above the
-- product norm (unbilled broken-period interest, Medium).
-- requires: loan_master
WITH l AS (
  SELECT l.*, coalesce(p.max_first_emi_gap_days, {{first_emi_gap_max_days}}) AS max_gap
  FROM v_loan l LEFT JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, disbursement_date, first_emi_date,
       days(disbursement_date, first_emi_date) AS gap_days, max_gap,
       CASE WHEN first_emi_date <= disbursement_date THEN 'first EMI on or before disbursement'
            ELSE 'first EMI gap above product norm' END AS reason,
       CASE WHEN first_emi_date <= disbursement_date THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM l
WHERE first_emi_date <= disbursement_date OR days(disbursement_date, first_emi_date) > max_gap
