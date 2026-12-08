-- RR-04 Month-on-Month Principal: increases in a LAN's principal not explained by a
-- disbursement in the month, and decreases with no receipt in the month.
-- requires: ead
-- param tolerance_abs = 1
WITH e AS (
  SELECT e.*, coalesce(lag(outstanding_principal) OVER w, opening_principal, 0) AS prev_pos,
         lag(tape) OVER w AS prev_tape, last_day(tape - INTERVAL 1 MONTH) AS m0
  FROM v_ead e WINDOW w AS (PARTITION BY lan ORDER BY tape)),
x AS (
  SELECT e.*, CASE WHEN disbursement_date > m0 AND disbursement_date <= tape THEN disbursed_amount ELSE 0 END AS disb,
         EXISTS (SELECT 1 FROM silver_collection_report r WHERE r.lan = e.lan
                 AND r.receipt_date > coalesce(e.prev_tape, e.m0) AND r.receipt_date <= e.tape) AS has_receipt
  FROM e)
SELECT lan AS entity_id, tape AS as_on_date, prev_pos AS expected, outstanding_principal AS actual,
       outstanding_principal - prev_pos AS difference, disb AS disbursed_in_month,
       abs(outstanding_principal - prev_pos) AS amount_at_risk,
       CASE WHEN outstanding_principal > prev_pos + disb + {{tolerance_abs}} THEN 'increase not explained by a disbursement'
            ELSE 'decrease with no receipt' END AS reason,
       _row_no AS source_row_no
FROM x
WHERE outstanding_principal > prev_pos + disb + {{tolerance_abs}}
   OR (prev_tape IS NOT NULL AND outstanding_principal < prev_pos - {{tolerance_abs}} AND NOT has_receipt)
