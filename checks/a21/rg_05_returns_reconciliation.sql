-- RG-05 Returns Reconciliation: gross advances, product advances, gross and net NPA and
-- provisions in the RBI returns, recomputed from the EAD for the same date.
-- requires: regulatory_returns, ead
-- param tolerance_abs = 1000
WITH e AS (
  SELECT tape, product_code, sum(outstanding_principal) AS pos,
         sum(outstanding_principal) FILTER (WHERE npa_flag) AS gnpa,
         sum(provision_amount) AS prov, sum(provision_amount) FILTER (WHERE npa_flag) AS prov_npa
  FROM v_ead GROUP BY ALL),
t AS (
  SELECT tape, 'GROSS_ADVANCES' AS item, sum(pos) AS v FROM e GROUP BY 1
  UNION ALL SELECT tape, 'GROSS_NPA', sum(gnpa) FROM e GROUP BY 1
  UNION ALL SELECT tape, 'PROVISIONS_TOTAL', sum(prov) FROM e GROUP BY 1
  UNION ALL SELECT tape, 'PROVISIONS_NPA', sum(prov_npa) FROM e GROUP BY 1
  UNION ALL SELECT tape, 'NET_NPA', sum(gnpa) - sum(prov_npa) FROM e GROUP BY 1
  UNION ALL SELECT tape, 'ADVANCES_' || product_code, pos FROM e),
r AS (
  SELECT return_line_item AS item, coalesce(as_on_date, _tape_date) AS tape, return_value, _row_no
  FROM silver_regulatory_returns)
SELECT r.item || '|' || strftime(r.tape, '%Y-%m-%d') AS entity_id, 'return_line' AS entity_type, r.item,
       r.tape AS as_on_date, coalesce(t.v, 0) AS expected, r.return_value AS actual,
       r.return_value - coalesce(t.v, 0) AS difference, abs(r.return_value - coalesce(t.v, 0)) AS amount_at_risk,
       CASE WHEN t.v IS NULL THEN 'return line has no matching figure in the EAD for that date'
            ELSE 'return figure differs from the EAD recomputation' END AS reason,
       CASE WHEN abs(r.return_value - coalesce(t.v, 0)) > greatest(abs(coalesce(t.v, 0)) * 0.01, {{tolerance_abs}} * 100)
            THEN 'High' ELSE 'Medium' END AS severity, r._row_no AS source_row_no
FROM r LEFT JOIN t ON t.item = r.item AND t.tape = r.tape
WHERE r.tape IN (SELECT tape FROM v_tapes)
  AND abs(r.return_value - coalesce(t.v, 0)) > {{tolerance_abs}}
