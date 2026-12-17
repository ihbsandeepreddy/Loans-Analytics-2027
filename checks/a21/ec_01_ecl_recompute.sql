-- EC-01 ECL Recompute: the model table's ECL rate per stage and product must equal the
-- probability-weighted PD x LGD (model arithmetic), and each loan's provision must equal EAD x
-- that rate. Differences above both tolerances are listed; the stage and product totals are in
-- the workbook's provision schedule.
-- requires: ead, ecl_model
-- param tolerance_abs = 100
-- param tolerance_pct = 5
-- severity high = abs(difference) > 100000
WITH m AS (
  SELECT stage, product_code, sum(pd_pct * scenario_weight_pct) / 100 AS pd, max(lgd_pct) AS lgd,
         max(ecl_pct) AS ecl_rate FROM silver_ecl_model GROUP BY ALL),
x AS (
  SELECT e.lan, e.stage, e.product_code, e.ead_amount, e.provision_amount, e._row_no, m.pd, m.lgd,
         e.ead_amount * m.pd * m.lgd / 10000 AS ecl
  FROM v_ead e JOIN m ON m.stage = e.stage AND m.product_code = e.product_code
  WHERE e.tape = {{as_on_date}})
SELECT stage || '|' || product_code AS entity_id, 'segment' AS entity_type, NULL AS stage, product_code,
       round(pd, 4) AS pd_pct, lgd AS lgd_pct, round(pd * lgd / 100, 4) AS expected, ecl_rate AS actual,
       round(ecl_rate - pd * lgd / 100, 4) AS difference, NULL AS amount_at_risk, NULL AS source_row_no,
       'ECL rate in the model table is not the probability-weighted PD x LGD' AS reason
FROM m WHERE ecl_rate IS NOT NULL AND abs(ecl_rate - pd * lgd / 100) > 0.01
UNION ALL
SELECT lan, 'lan', stage, product_code, round(pd, 4), lgd,
       round(ecl, 2), provision_amount, provision_amount - round(ecl, 2),
       ead_amount, _row_no,
       CASE WHEN provision_amount < ecl THEN 'provision below the recomputed ECL'
            ELSE 'provision above the recomputed ECL' END
FROM x
WHERE abs(coalesce(provision_amount, 0) - ecl) > {{tolerance_abs}}
  AND abs(coalesce(provision_amount, 0) - ecl) > ecl * {{tolerance_pct}} / 100
