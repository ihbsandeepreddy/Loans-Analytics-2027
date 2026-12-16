-- SA-04 Collections Expectation: for each month, EMIs falling due on loans that were current
-- or 1-30 DPD at the previous tape x the collection efficiency observed for that bucket (EMIs
-- collected / due over the whole period). Months whose bank credits fall short of the
-- expectation by more than shortfall_pct are listed: a shortfall with low reported DPD can
-- point to DPD understatement. The monthly figures are listed for the working paper (Low).
-- requires: repayment_schedule, ead, collection_report
-- param shortfall_pct = 10
WITH p AS (
  SELECT lan, tape, CASE WHEN dpd <= 0 THEN 'Current' WHEN dpd <= 30 THEN '1-30' ELSE '31+' END AS bucket
  FROM v_ead),
due AS (
  SELECT last_day(s.due_date) AS m, p.bucket, s.lan, s.emi_amount
  FROM silver_repayment_schedule s JOIN p ON p.lan = s.lan AND p.tape = last_day(s.due_date - INTERVAL 1 MONTH)
  WHERE last_day(s.due_date) IN (SELECT tape FROM v_tapes)),
rec AS (
  SELECT last_day(receipt_date) AS m, lan, sum(receipt_amount) AS amt FROM silver_collection_report
  WHERE upper(coalesce(receipt_status, '')) NOT IN ('BOUNCED', 'REVERSED', 'CANCELLED') GROUP BY ALL),
eff AS (
  SELECT d.bucket, sum(least(coalesce(r.amt, 0), d.emi_amount)) / nullif(sum(d.emi_amount), 0) AS eff
  FROM due d LEFT JOIN rec r ON r.lan = d.lan AND r.m = d.m GROUP BY 1),
exp AS (
  SELECT d.m, sum(d.emi_amount * e.eff) AS expected, sum(d.emi_amount) AS due
  FROM due d JOIN eff e USING (bucket) WHERE d.bucket IN ('Current', '1-30') GROUP BY 1),
bank AS (
  SELECT last_day(txn_date) AS m, sum(credit_amount) AS credits FROM silver_bank_statement
  WHERE credit_amount > 0 GROUP BY 1),
book AS (SELECT m, sum(amt) AS receipts FROM rec GROUP BY 1)
SELECT strftime(x.m, '%Y-%m') AS entity_id, 'segment' AS entity_type, x.m AS as_on_date, round(x.expected, 2) AS expected,
       coalesce(b.credits, k.receipts) AS actual, round(coalesce(b.credits, k.receipts) - x.expected, 2) AS difference,
       x.due AS emis_due, k.receipts AS receipts_booked, x.expected AS amount_at_risk,
       CASE WHEN coalesce(b.credits, k.receipts) < x.expected * (1 - {{shortfall_pct}} / 100)
            THEN 'collections short of the expectation from EMIs due on current loans: check DPD is not understated'
            ELSE 'collections expectation for the month (agree to bank credits)' END AS reason,
       CASE WHEN coalesce(b.credits, k.receipts) < x.expected * (1 - {{shortfall_pct}} / 100) THEN 'High' ELSE 'Low' END AS severity
FROM exp x LEFT JOIN bank b USING (m) LEFT JOIN book k USING (m)
