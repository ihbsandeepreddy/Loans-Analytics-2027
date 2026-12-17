-- EC-02 PD Back-test: loans in Stage 1 or 2 on the first tape, by product and stage; the
-- observed default rate (90+ DPD or written off by the latest tape, annualised over the months
-- observed) is compared with the probability-weighted PD. A binomial test flags segments whose
-- defaults exceed the PD at 95% (amber) or 99% (red) confidence.
-- requires: ead, ecl_model
-- param min_loans = 20
WITH f AS (SELECT min(tape) AS t0, max(tape) AS t1 FROM v_ead),
c AS (
  SELECT e.lan, e.product_code, e.stage FROM v_ead e, f
  WHERE e.tape = f.t0 AND e.stage IN ('STAGE1', 'STAGE2')),
d AS (
  SELECT DISTINCT lan FROM v_ead, f WHERE tape > f.t0 AND dpd > 90
  UNION SELECT lan FROM silver_write_off_register),
m AS (
  SELECT stage, product_code, sum(pd_pct * scenario_weight_pct) / 100 AS pd FROM silver_ecl_model GROUP BY ALL),
s AS (
  SELECT c.product_code, c.stage, count(*) AS n, count(d.lan) AS defaults, any_value(m.pd) AS pd,
         greatest(mdiff((SELECT t0 FROM f), (SELECT t1 FROM f)), 1) AS months
  FROM c LEFT JOIN d USING (lan) LEFT JOIN m ON m.stage = c.stage AND m.product_code = c.product_code
  GROUP BY ALL),
t AS (
  SELECT *, pd / 100 * months / 12 AS p, n * pd / 100 * months / 12 AS expected_defaults,
         (defaults - n * pd / 100 * months / 12) / nullif(sqrt(n * (pd / 100 * months / 12) * (1 - pd / 100 * months / 12)), 0) AS z
  FROM s)
SELECT product_code || '|' || stage AS entity_id, 'segment' AS entity_type, n AS loans, defaults AS actual,
       round(expected_defaults, 2) AS expected, round(defaults - expected_defaults, 2) AS difference,
       round(defaults * 100.0 / n * 12 / months, 2) AS observed_pd_pct_annual, pd AS model_pd_pct, round(z, 2) AS z_score,
       CASE WHEN z > 2.33 THEN 'observed defaults above the model PD (red, 99%)'
            ELSE 'observed defaults above the model PD (amber, 95%)' END AS reason,
       CASE WHEN z > 2.33 THEN 'High' ELSE 'Medium' END AS severity
FROM t WHERE z > 1.645 AND n >= {{min_loans}}
