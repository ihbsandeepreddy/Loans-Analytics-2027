-- FN-05 Loan Recycling: a receipt whose UTR is the UTR of another loan's disbursement, or a
-- receipt on an overdue loan of the same amount (within 1%) as a disbursement to another loan
-- paid into the same account within trace_window_days before, shows funds from a new loan
-- used to repay or regularise an older one.
-- requires: collection_report, disbursement_report
-- param trace_window_days = 7
WITH r AS (SELECT receipt_no, lan, receipt_date, receipt_amount, utr_no, dpd, customer_id, _row_no FROM silver_collection_report),
d AS (SELECT lan, disbursement_date, coalesce(tranche_amount, disbursed_amount) AS amt, utr_no, bank_account_no, customer_id FROM silver_disbursement_report),
c AS (SELECT customer_id, bank_account_no FROM v_customer),
u AS (
  SELECT r.lan, r.receipt_no, r.receipt_date, r.receipt_amount, r._row_no, d.lan AS funded_by, 'same UTR as a disbursement of another loan' AS how
  FROM r JOIN d ON d.utr_no = r.utr_no AND d.lan <> r.lan WHERE r.utr_no IS NOT NULL),
a AS (
  SELECT r.lan, r.receipt_no, r.receipt_date, r.receipt_amount, r._row_no, d.lan, 'amount disbursed to another loan into the payer''s account days earlier'
  FROM r JOIN c ON c.customer_id = r.customer_id
  JOIN d ON d.bank_account_no = c.bank_account_no AND d.lan <> r.lan
   AND r.receipt_date BETWEEN d.disbursement_date AND d.disbursement_date + {{trace_window_days}}
   AND abs(r.receipt_amount - d.amt) <= d.amt * 0.01
  WHERE coalesce(r.dpd, 0) > 0)
SELECT lan AS entity_id, receipt_no, funded_by AS funded_by_lan, receipt_date, receipt_amount AS amount_at_risk,
       how AS reason, 'High' AS severity, _row_no AS source_row_no
FROM (SELECT * FROM u UNION ALL SELECT * FROM a)
