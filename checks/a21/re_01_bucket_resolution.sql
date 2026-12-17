-- RE-01 Bucket Resolution: for each branch and DPD bucket at the start of each month, the
-- share normalised (back to current), stabilised (same bucket) and rolled forward. A branch
-- whose normalisation rate in a quarter-end month exceeds normalisation_multiple x its rate in
-- other months (with min_accounts accounts) is listed, as are receipts reversed after the
-- period that had cured an account at the reporting date.
-- requires: ead
-- param normalisation_multiple = 2
-- param min_accounts = 5
WITH t AS (SELECT tape, prev_tape FROM v_tapes WHERE prev_tape IS NOT NULL),
m AS (
  SELECT a.branch_code, t.tape, CASE WHEN a.dpd <= 30 THEN '1-30' WHEN a.dpd <= 60 THEN '31-60' ELSE '61-90' END AS bucket,
         CASE WHEN n.dpd <= 0 THEN 'normalised' WHEN (n.dpd - 1) // 30 = (a.dpd - 1) // 30 THEN 'stabilised'
              WHEN n.dpd < a.dpd THEN 'improved' ELSE 'rolled forward' END AS outcome
  FROM t JOIN v_ead a ON a.tape = t.prev_tape JOIN v_ead n ON n.lan = a.lan AND n.tape = t.tape
  WHERE a.dpd BETWEEN 1 AND 90),
r AS (
  SELECT branch_code, bucket, month(tape) IN (3, 6, 9, 12) AS qe, count(*) AS n, avg((outcome = 'normalised')::INT) * 100 AS norm_pct,
         max(tape) AS tape
  FROM m GROUP BY ALL),
q AS (SELECT a.*, b.norm_pct AS norm_other FROM r a JOIN r b ON b.branch_code = a.branch_code AND b.bucket = a.bucket AND NOT b.qe WHERE a.qe),
rv AS (
  SELECT c.lan, c.receipt_no, c.receipt_date, c.reversal_date, c.receipt_amount, c._row_no FROM silver_collection_report c
  WHERE c.reversal_date > {{as_on_date}} AND c.receipt_date <= {{as_on_date}})
SELECT branch_code || '|' || bucket AS entity_id, 'branch' AS entity_type, round(norm_other, 1) AS expected, round(norm_pct, 1) AS actual,
       round(norm_pct - norm_other, 1) AS difference, n AS accounts, NULL AS amount_at_risk,
       'normalisation at quarter-end far above the branch''s other months: check for window dressing' AS reason, 'Medium' AS severity,
       NULL AS source_row_no
FROM q WHERE n >= {{min_accounts}} AND norm_pct > {{normalisation_multiple}} * greatest(norm_other, 1)
UNION ALL
SELECT lan, 'lan', NULL, NULL, NULL, NULL, receipt_amount,
       'receipt before the reporting date reversed after it: DPD at the reporting date may be understated', 'High', _row_no
FROM rv
