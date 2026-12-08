-- II-08 Advance EMI: receipts carrying more than advance_emi_threshold EMIs in advance.
-- Interest charged on the advance must be reversed (SMS paras 7(5), 8): flags those with
-- no interest reversal in that month's Interest File.
-- requires: collection_report, loan_master
WITH c AS (
  SELECT c.*, l.emi_amount, last_day(c.receipt_date) AS tape
  FROM silver_collection_report c JOIN v_loan l USING (lan)
  WHERE c.advance_receipt_amount > l.emi_amount * {{advance_emi_threshold}})
SELECT c.receipt_no AS entity_id, 'receipt' AS entity_type, c.lan, c.receipt_date,
       c.advance_receipt_amount AS amount_at_risk, round(c.advance_receipt_amount / c.emi_amount, 2) AS emis_in_advance,
       coalesce(i.interest_reversed, 0) AS interest_reversed,
       'advance EMIs with no interest reversal' AS reason, c._row_no AS source_row_no
FROM c LEFT JOIN v_int i ON i.lan = c.lan AND i.tape = c.tape
WHERE coalesce(i.interest_reversed, 0) <= 0
