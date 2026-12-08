-- II-10 Effective Yield: interest / average EAD x 12 by product and month. Flags yields
-- outside the product ROI range and month-on-month swings above yield_swing_pct.
-- requires: interest_file, ead
-- param yield_swing_pct = 25
WITH e AS (SELECT tape, product_code, sum(ead_amount) AS ead FROM v_ead GROUP BY ALL),
i AS (SELECT i.tape, coalesce(i.product_code, l.product_code) AS product_code, sum(i.interest_income) AS income
      FROM v_int i LEFT JOIN v_loan l USING (lan) GROUP BY ALL),
y AS (
  SELECT e.tape, e.product_code, i.income, e.ead,
         (e.ead + coalesce(lag(e.ead) OVER w, e.ead)) / 2 AS avg_ead
  FROM e JOIN i USING (tape, product_code) WINDOW w AS (PARTITION BY e.product_code ORDER BY e.tape)),
z AS (
  SELECT y.*, round(income / nullif(avg_ead, 0) * 12 * 100, 2) AS yield_pct,
         lag(round(income / nullif(avg_ead, 0) * 12 * 100, 2)) OVER (PARTITION BY product_code ORDER BY tape) AS prev_yield
  FROM y)
SELECT z.product_code || '|' || z.tape AS entity_id, 'product|date' AS entity_type, z.tape AS as_on_date,
       z.yield_pct AS actual, p.min_roi_pct || ' - ' || p.max_roi_pct AS expected, z.prev_yield,
       z.ead AS amount_at_risk,
       CASE WHEN z.yield_pct < p.min_roi_pct * 0.5 OR z.yield_pct > p.max_roi_pct * 1.25 THEN 'yield outside the ROI range'
            ELSE 'yield swing above ' || {{yield_swing_pct}} || '%' END AS reason
FROM z LEFT JOIN silver_product_master_rate_grid p USING (product_code)
WHERE z.yield_pct < p.min_roi_pct * 0.5 OR z.yield_pct > p.max_roi_pct * 1.25
   OR abs(z.yield_pct - z.prev_yield) > abs(z.prev_yield) * {{yield_swing_pct}} / 100
