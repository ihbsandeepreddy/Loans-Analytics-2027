-- RR-11 Collections to Bank: receipts with a UTR must match a bank credit by UTR and
-- amount; cash receipts must match the agent's cash deposit for the day (Cash Receipt
-- Register vs "CASH DEPOSIT/<agent>" credits); receipts in suspense and bank credits with
-- no receipt are listed with their age.
-- requires: collection_report, bank_statement
-- param tolerance_abs = 1
WITH cr AS (SELECT * FROM silver_bank_statement WHERE credit_amount > 0),
cash_bank AS (
  SELECT txn_date AS d, regexp_extract(narration, 'CASH DEPOSIT/(\S+)', 1) AS agent_id,
         sum(credit_amount) AS amt, min(_row_no) AS _row_no
  FROM cr WHERE regexp_matches(coalesce(narration, ''), '^CASH DEPOSIT/') GROUP BY ALL),
cash_book AS (
  SELECT deposit_date AS d, agent_id, sum(receipt_amount) AS amt, count(*) AS receipts
  FROM silver_agent_collection_register GROUP BY ALL),
m AS (
  SELECT c.receipt_no, c.lan, c.utr_no, c.receipt_amount, c.receipt_mode, c.receipt_date, c._row_no,
         c.suspense_amount, count(b.utr_no) AS n, sum(b.credit_amount) AS credit
  FROM silver_collection_report c LEFT JOIN cr b ON b.utr_no = c.utr_no
  WHERE c.utr_no IS NOT NULL OR coalesce(c.suspense_amount, 0) > 0
  GROUP BY ALL)
SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, utr_no, receipt_mode,
       receipt_amount AS expected, credit AS actual, credit - receipt_amount AS difference,
       receipt_amount AS amount_at_risk, days(receipt_date, {{period_end}}) AS age_days,
       CASE WHEN coalesce(suspense_amount, 0) > 0 THEN 'receipt in suspense'
            WHEN n = 0 THEN 'no bank credit for the UTR'
            ELSE 'bank credit differs' END AS reason,
       _row_no AS source_row_no
FROM m
WHERE coalesce(suspense_amount, 0) > 0
   OR (utr_no IS NOT NULL AND (n = 0 OR abs(credit - receipt_amount) > {{tolerance_abs}}))
UNION ALL
SELECT coalesce(k.agent_id, b.agent_id) || '|' || coalesce(k.d, b.d), 'agent|date', NULL, NULL, 'CASH',
       k.amt, b.amt, coalesce(b.amt, 0) - coalesce(k.amt, 0),
       abs(coalesce(b.amt, 0) - coalesce(k.amt, 0)), days(coalesce(k.d, b.d), {{period_end}}),
       CASE WHEN b.amt IS NULL THEN 'cash collected, not deposited'
            WHEN k.amt IS NULL THEN 'cash deposit with no receipts'
            ELSE 'cash deposit differs from receipts' END, b._row_no
FROM cash_book k FULL JOIN cash_bank b ON b.d = k.d AND b.agent_id = k.agent_id
WHERE abs(coalesce(b.amt, 0) - coalesce(k.amt, 0)) > {{tolerance_abs}}
UNION ALL
SELECT coalesce(b.utr_no, b.bank_account_no), 'utr', b.lan, b.utr_no, NULL, NULL, b.credit_amount, NULL,
       b.credit_amount, days(b.txn_date, {{period_end}}), 'bank credit with no receipt', b._row_no
FROM cr b
WHERE NOT regexp_matches(coalesce(b.narration, ''), '^CASH DEPOSIT/')
  AND (b.utr_no IS NULL OR b.utr_no NOT IN (SELECT utr_no FROM silver_collection_report WHERE utr_no IS NOT NULL))
