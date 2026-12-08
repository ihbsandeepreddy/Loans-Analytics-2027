-- NP-07 NPA Appropriation: receipts on loans that were NPA at the previous tape, with their
-- split. A split that does not add up to the receipt is High; the rest are listed (Low)
-- for the recovery / income presentation review.
-- requires: collection_report, ead
-- param tolerance_abs = 1
SELECT c.receipt_no AS entity_id, 'receipt' AS entity_type, c.lan, c.receipt_date,
       c.receipt_amount AS expected,
       coalesce(c.principal_allocated, 0) + coalesce(c.interest_allocated, 0) + coalesce(c.charges_allocated, 0) AS actual,
       c.principal_allocated, c.interest_allocated, c.charges_allocated, c.receipt_amount AS amount_at_risk,
       CASE WHEN abs(c.receipt_amount - coalesce(c.principal_allocated, 0) - coalesce(c.interest_allocated, 0)
                     - coalesce(c.charges_allocated, 0)) > {{tolerance_abs}}
            THEN 'split does not add up to the receipt' ELSE 'receipt on an NPA loan' END AS reason,
       CASE WHEN abs(c.receipt_amount - coalesce(c.principal_allocated, 0) - coalesce(c.interest_allocated, 0)
                     - coalesce(c.charges_allocated, 0)) > {{tolerance_abs}} THEN 'High' ELSE 'Low' END AS severity,
       c._row_no AS source_row_no
FROM silver_collection_report c
JOIN v_ead e ON e.lan = c.lan AND e.tape = last_day(c.receipt_date - INTERVAL 1 MONTH)
WHERE e.npa_flag
