-- EC-09 ECL Sensitivity: portfolio ECL recomputed (EAD x weighted PD x LGD) with PD up and
-- down by pd_shock_pct %, LGD up and down by lgd_shock_points, 100% downside weight, and all
-- Stage 1 loans over 15 DPD moved to Stage 2. Each scenario is listed with its change, for
-- audit focus and disclosure; changes above material_change_pct are Medium.
-- requires: ead, ecl_model
-- param pd_shock_pct = 10
-- param lgd_shock_points = 5
-- param material_change_pct = 10
WITH m AS (
  SELECT stage, product_code, scenario_name, pd_pct, lgd_pct, scenario_weight_pct FROM silver_ecl_model),
e AS (SELECT lan, stage, product_code, dpd, ead_amount FROM v_ead WHERE tape = {{as_on_date}}),
f AS (
  SELECT stage, product_code, sum(pd_pct * scenario_weight_pct) / 100 AS pd, max(lgd_pct) AS lgd,
         max(pd_pct) FILTER (WHERE upper(scenario_name) LIKE 'DOWN%') AS pd_down FROM m GROUP BY ALL),
x AS (
  SELECT e.*, f.pd, f.lgd, f.pd_down, f2.pd AS pd_s2, f2.lgd AS lgd_s2
  FROM e JOIN f ON f.stage = e.stage AND f.product_code = e.product_code
  LEFT JOIN f f2 ON f2.stage = 'STAGE2' AND f2.product_code = e.product_code),
s AS (
  SELECT 'Base' AS scenario, sum(ead_amount * pd * lgd) / 10000 AS ecl FROM x
  UNION ALL SELECT 'PD +' || {{pd_shock_pct}} || '%', sum(ead_amount * least(pd * (1 + {{pd_shock_pct}} / 100), 100) * lgd) / 10000 FROM x
  UNION ALL SELECT 'PD -' || {{pd_shock_pct}} || '%', sum(ead_amount * pd * (1 - {{pd_shock_pct}} / 100) * lgd) / 10000 FROM x
  UNION ALL SELECT 'LGD +' || {{lgd_shock_points}} || ' points', sum(ead_amount * pd * least(lgd + {{lgd_shock_points}}, 100)) / 10000 FROM x
  UNION ALL SELECT 'LGD -' || {{lgd_shock_points}} || ' points', sum(ead_amount * pd * greatest(lgd - {{lgd_shock_points}}, 0)) / 10000 FROM x
  UNION ALL SELECT '100% downside scenario', sum(ead_amount * coalesce(pd_down, pd) * lgd) / 10000 FROM x
  UNION ALL SELECT 'Stage 2 from 16 DPD', sum(ead_amount * CASE WHEN stage = 'STAGE1' AND dpd > 15 THEN coalesce(pd_s2 * lgd_s2, pd * lgd) ELSE pd * lgd END) / 10000 FROM x),
b AS (SELECT ecl FROM s WHERE scenario = 'Base')
SELECT s.scenario AS entity_id, 'portfolio' AS entity_type, round(b.ecl, 2) AS expected, round(s.ecl, 2) AS actual,
       round(s.ecl - b.ecl, 2) AS difference, round((s.ecl - b.ecl) * 100 / nullif(b.ecl, 0), 2) AS change_pct,
       abs(round(s.ecl - b.ecl, 2)) AS amount_at_risk,
       'ECL sensitivity to the assumption: note for audit focus and disclosure' AS reason,
       CASE WHEN abs(s.ecl - b.ecl) * 100 / nullif(b.ecl, 0) > {{material_change_pct}} THEN 'Medium' ELSE 'Low' END AS severity
FROM s, b WHERE s.scenario <> 'Base'
