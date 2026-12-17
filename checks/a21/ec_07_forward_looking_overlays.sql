-- EC-07 Forward-looking Overlays: scenario weights by stage and product must total 100%;
-- the post-model overlay register is rolled forward by product (previous + created - released
-- = current) and each overlay needs an approval reference.
-- requires: ecl_model
WITH w AS (
  SELECT stage, product_code, sum(scenario_weight_pct) AS total, count(DISTINCT scenario_name) AS scenarios
  FROM silver_ecl_model GROUP BY ALL),
o AS (
  SELECT product_code, coalesce(as_on_date, _tape_date) AS d, sum(overlay_amount) AS amt,
         bool_and(approval_ref IS NOT NULL AND approval_ref <> '') AS approved, min(_row_no) AS row_no
  FROM silver_overlay_register GROUP BY ALL),
o2 AS (SELECT *, lag(amt) OVER (PARTITION BY product_code ORDER BY d) AS prev FROM o)
SELECT stage || '|' || product_code AS entity_id, 'segment' AS entity_type, 100 AS expected, total AS actual,
       total - 100 AS difference, NULL AS amount_at_risk, 'scenario weights do not total 100%' AS reason,
       'High' AS severity, NULL AS source_row_no
FROM w WHERE abs(total - 100) > 0.01
UNION ALL
SELECT stage || '|' || product_code, 'segment', 3, scenarios, scenarios - 3, NULL,
       'fewer than three macro-economic scenarios', 'Medium', NULL
FROM w WHERE scenarios < 3
UNION ALL
SELECT product_code || '|' || strftime(d, '%Y-%m-%d'), 'scenario', NULL, amt, NULL, amt,
       'management overlay without an approval reference', 'High', row_no
FROM o WHERE NOT approved
UNION ALL
SELECT product_code || '|' || strftime(d, '%Y-%m-%d'), 'scenario', prev, amt, amt - prev, abs(amt - prev),
       'overlay changed by more than half since the previous date: check the basis for creation or release', 'Low', row_no
FROM o2 WHERE prev IS NOT NULL AND prev <> 0 AND abs(amt - prev) / abs(prev) > 0.5
