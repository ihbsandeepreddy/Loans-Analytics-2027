-- EI-02 EIR Amortisation: per loan and month, unamortised fees at the previous tape less
-- the month's amortisation should equal the closing unamortised amount (a new loan's first
-- balance is its net deferred fee: processing fee - DSA commission + subvention). The
-- portfolio closing balance is agreed to the deferred fee balance in the trial balance
-- (GL 250100, compared in absolute value).
-- requires: eir_schedule
-- param tolerance_abs = 10
-- param deferred_fee_gl = '250100'
WITH s AS (
  SELECT lan, coalesce(as_on_date, _tape_date) AS d, unamortised_fee_amount AS bal,
         eir_amortisation_amount AS amort, _row_no,
         lag(unamortised_fee_amount) OVER (PARTITION BY lan ORDER BY coalesce(as_on_date, _tape_date)) AS prev_bal
  FROM silver_eir_schedule),
tb AS (
  SELECT coalesce(as_on_date, _tape_date) AS d, abs(sum(gl_balance)) AS gl
  FROM silver_gl_tb WHERE CAST(gl_code AS VARCHAR) = {{deferred_fee_gl}} GROUP BY 1),
pf AS (SELECT d, sum(bal) AS bal FROM s GROUP BY 1)
SELECT lan AS entity_id, 'lan' AS entity_type, d AS as_on_date, prev_bal - amort AS expected, bal AS actual,
       bal - (prev_bal - amort) AS difference, abs(bal - (prev_bal - amort)) AS amount_at_risk,
       'unamortised fee does not roll forward (opening - amortised = closing)' AS reason, 'Medium' AS severity,
       _row_no AS source_row_no
FROM s WHERE prev_bal IS NOT NULL AND abs(bal - (prev_bal - amort)) > {{tolerance_abs}}
UNION ALL
SELECT 'Deferred fees|' || strftime(pf.d, '%Y-%m-%d'), 'gl_account', pf.d, pf.bal, tb.gl, tb.gl - pf.bal, abs(tb.gl - pf.bal),
       'unamortised fees in the EIR schedules do not agree to the trial balance', 'High', NULL
FROM pf JOIN tb USING (d) WHERE abs(tb.gl - pf.bal) > {{tolerance_abs}} * 100
