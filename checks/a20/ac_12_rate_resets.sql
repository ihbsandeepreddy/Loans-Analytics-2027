-- AC-12 Rate Resets: the new ROI after a reset must equal benchmark + spread. A revised
-- EMI / tenure and the customer intimation are checked on file (assisted).
-- requires: rate_reset_log
-- param tolerance_pct = 0.001
SELECT r.lan AS entity_id, r.reset_date, r.benchmark_pct + r.spread_pct AS expected,
       r.roi_after_pct AS actual, r.roi_after_pct - (r.benchmark_pct + r.spread_pct) AS difference,
       l.emi_amount AS amount_at_risk, r._row_no AS source_row_no
FROM silver_rate_reset_log r LEFT JOIN v_loan l USING (lan)
WHERE abs(r.roi_after_pct - (r.benchmark_pct + r.spread_pct)) > {{tolerance_pct}}
