-- NP-24 Stage 3 Coverage Fell: Stage 3 provision / EAD by product, previous vs current
-- tape. Flags a fall of more than coverage_fall_pct percentage points.
-- requires: ead
-- param coverage_fall_pct = 0.5
WITH c AS (
  SELECT tape, product_code, sum(provision_amount) AS prov, sum(ead_amount) AS ead,
         round(sum(provision_amount) / nullif(sum(ead_amount), 0) * 100, 4) AS coverage_pct
  FROM v_ead WHERE stage = 'STAGE3' GROUP BY ALL),
d AS (SELECT *, lag(coverage_pct) OVER (PARTITION BY product_code ORDER BY tape) AS prev_cov FROM c)
SELECT product_code || '|' || tape AS entity_id, 'product|date' AS entity_type, tape AS as_on_date,
       prev_cov AS expected, coverage_pct AS actual, coverage_pct - prev_cov AS difference, ead AS amount_at_risk
FROM d WHERE prev_cov IS NOT NULL AND coverage_pct < prev_cov - {{coverage_fall_pct}}
