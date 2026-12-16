-- EI-04 Revised Cash Flows: floating-rate loans whose rate changed at a reset must have the
-- EIR re-estimated from the reset date (the EIR on the first tape after the reset should move
-- with the rate). Fixed-rate loans with a part-prepayment must show a catch-up adjustment in
-- the unamortised fee in that month (the balance should not just roll forward).
-- requires: rate_reset_log, eir_schedule
-- param tolerance_abs = 1
WITH e AS (
  SELECT lan, coalesce(as_on_date, _tape_date) AS d, eir_pct, unamortised_fee_amount AS bal,
         eir_amortisation_amount AS amort, _row_no FROM silver_eir_schedule),
r AS (
  SELECT lan, reset_date, roi_before_pct, roi_after_pct, _row_no FROM silver_rate_reset_log
  WHERE roi_after_pct IS DISTINCT FROM roi_before_pct),
rr AS (
  SELECT r.*, (SELECT arg_max(e.eir_pct, e.d) FROM e WHERE e.lan = r.lan AND e.d < r.reset_date) AS eir_before,
         (SELECT arg_min(e.eir_pct, e.d) FROM e WHERE e.lan = r.lan AND e.d >= r.reset_date) AS eir_after
  FROM r),
pp AS (
  SELECT c.lan, last_day(c.receipt_date) AS d, sum(c.part_payment_amount) AS part_paid
  FROM silver_collection_report c JOIN v_loan m USING (lan)
  WHERE c.part_payment_amount > 0 AND upper(coalesce(m.rate_type, 'FIXED')) NOT LIKE 'FLOAT%' GROUP BY ALL),
ppx AS (
  SELECT pp.*, e.bal, e._row_no,
         (SELECT arg_max(p.bal, p.d) FROM e p WHERE p.lan = pp.lan AND p.d < pp.d) - e.amort AS rolled
  FROM pp JOIN e ON e.lan = pp.lan AND e.d = pp.d)
SELECT lan AS entity_id, reset_date AS as_on_date, roi_after_pct - roi_before_pct AS rate_change,
       eir_before AS expected, eir_after AS actual, NULL AS amount_at_risk,
       'rate reset but the EIR was not re-estimated from the reset date' AS reason, 'Medium' AS severity,
       _row_no AS source_row_no
FROM rr WHERE eir_after IS NOT NULL AND eir_before IS NOT NULL AND eir_after = eir_before
UNION ALL
SELECT lan, d, NULL, rolled, bal, part_paid,
       'part-prepayment with no EIR catch-up adjustment to the unamortised fee', 'Medium', _row_no
FROM ppx WHERE rolled IS NOT NULL AND abs(bal - rolled) <= {{tolerance_abs}}
