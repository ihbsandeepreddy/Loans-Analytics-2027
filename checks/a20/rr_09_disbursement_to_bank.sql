-- RR-09 Disbursement to Bank: each disbursement must match one bank debit by UTR, for the
-- net amount disbursed and on the disbursement date; bank debits from the disbursement
-- account with no disbursement are listed too.
-- requires: disbursement_report, bank_statement
-- param tolerance_abs = 1
WITH deb AS (SELECT * FROM silver_bank_statement WHERE debit_amount > 0),
m AS (
  SELECT d.lan, d.utr_no, d.net_disbursed_amount, d.disbursed_amount, d.disbursement_date, d._row_no,
         count(b.utr_no) AS n, max(b.debit_amount) AS debit_amount, max(b.txn_date) AS txn_date
  FROM silver_disbursement_report d LEFT JOIN deb b ON b.utr_no = d.utr_no
  GROUP BY ALL)
SELECT lan AS entity_id, 'lan' AS entity_type, utr_no, net_disbursed_amount AS expected,
       debit_amount AS actual, debit_amount - net_disbursed_amount AS difference,
       disbursed_amount AS amount_at_risk,
       CASE WHEN n = 0 THEN 'no bank debit for the UTR'
            WHEN n > 1 THEN 'UTR matches more than one debit'
            WHEN abs(debit_amount - net_disbursed_amount) > {{tolerance_abs}} THEN 'amount differs'
            ELSE 'date differs' END AS reason,
       _row_no AS source_row_no
FROM m
WHERE n <> 1 OR abs(debit_amount - net_disbursed_amount) > {{tolerance_abs}} OR txn_date <> disbursement_date
UNION ALL
SELECT coalesce(b.lan, b.utr_no), CASE WHEN b.lan IS NULL THEN 'utr' ELSE 'lan' END, b.utr_no, NULL,
       b.debit_amount, NULL, b.debit_amount, 'bank debit with no disbursement', b._row_no
FROM deb b
WHERE b.utr_no IS NULL OR b.utr_no NOT IN (SELECT utr_no FROM silver_disbursement_report WHERE utr_no IS NOT NULL)
