-- FN-10 Agent Leakage: cash receipts deposited more than deposit_lag_days after collection,
-- receipts reversed or cancelled after issue, and agents whose share of late deposits exceeds
-- agent_late_pct. Late receipts are listed by loan with the agent; agents above the share are
-- listed too.
-- requires: agent_collection_register
-- param deposit_lag_days = 3
-- param agent_late_pct = 10
WITH a AS (
  SELECT g.*, date_diff('day', g.receipt_date, g.deposit_date) AS lag, c.reversal_date, c.receipt_status
  FROM silver_agent_collection_register g LEFT JOIN silver_collection_report c USING (receipt_no)),
ag AS (
  SELECT agent_id, count(*) AS n, count(*) FILTER (WHERE lag > {{deposit_lag_days}} OR deposit_date IS NULL) AS late,
         sum(receipt_amount) FILTER (WHERE lag > {{deposit_lag_days}} OR deposit_date IS NULL) AS late_amt
  FROM a GROUP BY 1)
SELECT lan AS entity_id, 'lan' AS entity_type, agent_id, receipt_no, receipt_date, deposit_date, lag AS deposit_lag_days,
       receipt_amount AS amount_at_risk,
       CASE WHEN deposit_date IS NULL THEN 'cash collected but never deposited'
            WHEN reversal_date IS NOT NULL OR upper(coalesce(receipt_status, '')) IN ('REVERSED', 'CANCELLED') THEN 'receipt reversed or cancelled after issue'
            ELSE 'cash deposited ' || lag || ' days after collection' END AS reason,
       CASE WHEN deposit_date IS NULL OR lag > 3 * {{deposit_lag_days}} THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM a WHERE deposit_date IS NULL OR lag > {{deposit_lag_days}} OR reversal_date IS NOT NULL
   OR upper(coalesce(receipt_status, '')) IN ('REVERSED', 'CANCELLED')
UNION ALL
SELECT agent_id, 'agent', agent_id, NULL, NULL, NULL, NULL, late_amt,
       late || ' of ' || n || ' cash receipts deposited late', 'High', NULL
FROM ag WHERE n >= 10 AND late * 100.0 / n > {{agent_late_pct}}
