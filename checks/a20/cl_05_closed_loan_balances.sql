-- CL-05 Closed Loan Balances: for closed loans, the outstanding at closure less the final
-- receipt and any waiver must be nil. A shortfall without a waiver is High; a waiver with no
-- approval reference is Medium.
-- requires: closed_loan_list, collection_report
-- param tolerance_abs = 1
WITH r AS (
  SELECT lan, arg_max(receipt_amount, (receipt_date, receipt_no)) AS last_receipt,
         max(receipt_date) AS last_receipt_date
  FROM silver_collection_report
  WHERE coalesce(receipt_status, 'CLEARED') NOT IN ('BOUNCED', 'REVERSED')
  GROUP BY lan)
SELECT c.lan AS entity_id, c.closure_date, c.closure_type, r.last_receipt_date,
       c.outstanding_at_closure AS expected,
       coalesce(r.last_receipt, 0) + coalesce(c.waiver_amount, 0) AS actual,
       c.outstanding_at_closure - coalesce(r.last_receipt, 0) - coalesce(c.waiver_amount, 0) AS difference,
       abs(c.outstanding_at_closure - coalesce(r.last_receipt, 0) - coalesce(c.waiver_amount, 0)) AS amount_at_risk,
       c.waiver_amount, c.approval_ref,
       CASE WHEN abs(c.outstanding_at_closure - coalesce(r.last_receipt, 0) - coalesce(c.waiver_amount, 0))
                 > {{tolerance_abs}} THEN 'closing receipt does not clear the balance'
            ELSE 'waiver without approval reference' END AS reason,
       CASE WHEN abs(c.outstanding_at_closure - coalesce(r.last_receipt, 0) - coalesce(c.waiver_amount, 0))
                 > {{tolerance_abs}} THEN 'High' ELSE 'Medium' END AS severity,
       c._row_no AS source_row_no, c._load_id AS source_load_id
FROM silver_closed_loan_list c LEFT JOIN r USING (lan)
WHERE c.closure_type <> 'SETTLEMENT'
  AND (abs(c.outstanding_at_closure - coalesce(r.last_receipt, 0) - coalesce(c.waiver_amount, 0)) > {{tolerance_abs}}
       OR (coalesce(c.waiver_amount, 0) > 0 AND c.approval_ref IS NULL))
