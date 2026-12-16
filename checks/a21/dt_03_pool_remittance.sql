-- DT-03 Pool Remittance: per pool and month, collections on the pool's loans x investor
-- share against what was remitted (the register's remittance figures, else bank debits whose
-- narration names the pool; when no debit names the pool at all, each month is listed Low for
-- agreement to the investor statement). A shortfall above tolerance_abs means the investors' share may
-- have been kept or taken to own income.
-- requires: assignment_register, collection_report
-- param tolerance_abs = 1000
WITH p AS (SELECT lan, pool_id, coalesce(investor_share_pct, 100 - coalesce(retained_pct, 0)) AS share FROM silver_assignment_register),
c AS (
  SELECT p.pool_id, last_day(c.receipt_date) AS m, sum(c.receipt_amount * p.share / 100) AS due
  FROM silver_collection_report c JOIN p USING (lan)
  WHERE upper(coalesce(c.receipt_status, '')) NOT IN ('BOUNCED', 'REVERSED', 'CANCELLED') GROUP BY ALL),
b AS (
  SELECT p.pool_id, last_day(s.txn_date) AS m, sum(s.debit_amount) AS remitted
  FROM silver_bank_statement s JOIN (SELECT DISTINCT pool_id FROM p) p ON s.narration ILIKE '%' || p.pool_id || '%'
  WHERE s.debit_amount > 0 GROUP BY ALL),
seen AS (SELECT DISTINCT pool_id FROM b)
SELECT c.pool_id || '|' || strftime(c.m, '%Y-%m') AS entity_id, 'pool' AS entity_type, c.m AS as_on_date, round(c.due, 2) AS expected,
       coalesce(b.remitted, 0) AS actual, round(coalesce(b.remitted, 0) - c.due, 2) AS difference, round(c.due - coalesce(b.remitted, 0), 2) AS amount_at_risk,
       CASE WHEN c.pool_id NOT IN (SELECT pool_id FROM seen) THEN 'no bank debit names the pool: agree the remittance to the investor statement'
            WHEN b.remitted IS NULL THEN 'no remittance to the investors found for the month''s pool collections'
            ELSE 'remittance short of the investors'' share of pool collections' END AS reason,
       CASE WHEN c.pool_id NOT IN (SELECT pool_id FROM seen) THEN 'Low' ELSE 'High' END AS severity
FROM c LEFT JOIN b USING (pool_id, m)
WHERE c.m IN (SELECT tape FROM v_tapes) AND c.due - coalesce(b.remitted, 0) > {{tolerance_abs}}
