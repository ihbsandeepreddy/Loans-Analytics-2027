-- EC-08 ECL Segmentation: per product, observed 90+ DPD rates are compared across risk
-- grades within the product (chi-square, 95%); products where grades default very
-- differently are not homogeneous segments. Segments with fewer than min_defaults defaults
-- cannot support a PD estimate.
-- requires: ead, loan_master
-- param min_defaults = 5
WITH l AS (
  SELECT e.lan, any_value(e.product_code) AS product_code, any_value(coalesce(m.risk_grade, 'ungraded')) AS grade,
         max(e.dpd) > 90 OR e.lan IN (SELECT lan FROM silver_write_off_register) AS dflt
  FROM v_ead e JOIN v_loan m USING (lan) GROUP BY e.lan),
g AS (SELECT product_code, grade, count(*) AS n, count(*) FILTER (WHERE dflt) AS d FROM l GROUP BY ALL),
p AS (SELECT product_code, sum(n) AS n, sum(d) AS d, count(*) AS grades FROM g GROUP BY 1),
chi AS (
  SELECT g.product_code, sum(power(g.d - g.n * p.d / p.n, 2) / nullif(g.n * p.d / p.n, 0)
                             + power((g.n - g.d) - g.n * (p.n - p.d) / p.n, 2) / nullif(g.n * (p.n - p.d) / p.n, 0)) AS chi2,
         any_value(p.grades) - 1 AS df, any_value(p.d) AS defaults, any_value(p.n) AS loans
  FROM g JOIN p USING (product_code) GROUP BY 1)
SELECT product_code AS entity_id, 'segment' AS entity_type, loans, defaults AS actual, {{min_defaults}} AS expected,
       NULL AS chi_square, 'too few defaults in the segment to estimate PD reliably' AS reason, 'Medium' AS severity
FROM chi WHERE defaults < {{min_defaults}}
UNION ALL
SELECT product_code, 'segment', loans, defaults, NULL, round(chi2, 2),
       'risk grades within the segment default at significantly different rates (chi-square): consider splitting', 'Medium'
FROM chi WHERE df >= 1 AND defaults >= {{min_defaults}}
  AND chi2 > CASE df WHEN 1 THEN 3.84 WHEN 2 THEN 5.99 WHEN 3 THEN 7.81 WHEN 4 THEN 9.49 ELSE 11.07 + (df - 5) * 1.6 END
