-- FN-06 Multivariate Outliers: within each product, z-scores of loan amount / annual income,
-- loan / asset cost (LTV), tenure, ROI and hours from application to approval are combined
-- (root of the sum of squares). The top top_pct % of loans by score are listed for review.
-- requires: loan_master, customer_master
-- param top_pct = 1
WITH ev AS (
  SELECT lan, date_diff('minute', min(event_timestamp) FILTER (WHERE event_name = 'APPLICATION_CREATED'),
                        min(coalesce(approval_timestamp, event_timestamp)) FILTER (WHERE event_name = 'CREDIT_APPROVED')) / 60.0 AS hrs
  FROM silver_event_log GROUP BY 1),
f AS (
  SELECT m.lan, m.product_code, m.disbursed_amount, m._row_no,
         ln(greatest(m.disbursed_amount / nullif(coalesce(m.monthly_income, c.monthly_income) * 12, 0), 0.0001)) AS f1,
         m.disbursed_amount / nullif(m.asset_cost, 0) AS f2, m.tenure_months::DOUBLE AS f3, m.roi_pct::DOUBLE AS f4,
         ln(greatest(ev.hrs, 0) + 1) AS f5
  FROM v_loan m LEFT JOIN v_customer c USING (customer_id) LEFT JOIN ev USING (lan)
  WHERE m.disbursed_amount > 0),
z AS (
  SELECT *, sqrt(
      coalesce(power((f1 - avg(f1) OVER w) / nullif(stddev_samp(f1) OVER w, 0), 2), 0)
    + coalesce(power((f2 - avg(f2) OVER w) / nullif(stddev_samp(f2) OVER w, 0), 2), 0)
    + coalesce(power((f3 - avg(f3) OVER w) / nullif(stddev_samp(f3) OVER w, 0), 2), 0)
    + coalesce(power((f4 - avg(f4) OVER w) / nullif(stddev_samp(f4) OVER w, 0), 2), 0)
    + coalesce(power((f5 - avg(f5) OVER w) / nullif(stddev_samp(f5) OVER w, 0), 2), 0)) AS score
  FROM f WINDOW w AS (PARTITION BY product_code)),
r AS (SELECT *, percent_rank() OVER (ORDER BY score DESC) AS pr FROM z)
SELECT lan AS entity_id, product_code, round(score, 2) AS outlier_score, round(exp(f1), 2) AS loan_to_income,
       round(f2 * 100, 1) AS ltv_pct, f3 AS tenure_months, f4 AS roi_pct, round(exp(f5) - 1, 1) AS approval_hours,
       disbursed_amount AS amount_at_risk, 'loan is a multivariate outlier against its product' AS reason,
       'Low' AS severity, _row_no AS source_row_no
FROM r WHERE pr < {{top_pct}} / 100.0
