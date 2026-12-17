-- EC-03 LGD Back-test: for loans that defaulted (NPA date) and were closed, repossessed and
-- sold, or written off, realised LGD = 1 - PV of recoveries after default (collections,
-- repossession sale, settlement, write-off recoveries), discounted to the default date at the
-- loan's EIR, / EAD at default. Products whose average realised LGD exceeds the model LGD by
-- more than lgd_gap_points are listed, with the loans that drive them.
-- requires: npa_report, ecl_model
-- param lgd_gap_points = 10
WITH dflt AS (
  SELECT lan, min(npa_date) AS npa_date, arg_min(outstanding_principal, coalesce(as_on_date, _tape_date)) AS ead0
  FROM silver_npa_report WHERE npa_date IS NOT NULL GROUP BY 1),
eir AS (SELECT lan, avg(eir_pct) AS eir FROM silver_eir_schedule GROUP BY 1),
rec AS (
  SELECT lan, receipt_date AS d, receipt_amount AS amt FROM silver_collection_report
  UNION ALL SELECT lan, sale_date, sale_proceeds_amount FROM silver_repossession_register
  UNION ALL SELECT lan, closure_date, settlement_amount FROM silver_closed_loan_list
  UNION ALL SELECT lan, write_off_date, recovery_amount FROM silver_write_off_register),
pv AS (
  SELECT d.lan, d.npa_date, d.ead0,
         sum(r.amt / power(1 + coalesce(e.eir, 12) / 100, days(d.npa_date, r.d) / 365.0)) AS pv_rec
  FROM dflt d LEFT JOIN rec r ON r.lan = d.lan AND r.d > d.npa_date AND r.amt > 0
  LEFT JOIN eir e ON e.lan = d.lan GROUP BY ALL),
l AS (
  SELECT p.*, m.product_code, greatest(0, 1 - coalesce(pv_rec, 0) / nullif(ead0, 0)) * 100 AS lgd_real,
         (SELECT max(lgd_pct) FROM silver_ecl_model x WHERE x.product_code = m.product_code AND x.stage = 'STAGE3') AS lgd_model
  FROM pv p JOIN v_loan m USING (lan)
  WHERE ead0 > 0 AND (p.lan IN (SELECT lan FROM silver_closed_loan_list) OR p.lan IN (SELECT lan FROM silver_write_off_register)
                      OR p.lan IN (SELECT lan FROM silver_repossession_register WHERE sale_date IS NOT NULL))),
g AS (SELECT product_code, avg(lgd_real) AS lgd_real, any_value(lgd_model) AS lgd_model, count(*) AS n FROM l GROUP BY 1)
SELECT l.lan AS entity_id, 'lan' AS entity_type, l.product_code, round(l.lgd_real, 2) AS actual, l.lgd_model AS expected,
       round(l.lgd_real - l.lgd_model, 2) AS difference, l.ead0 AS amount_at_risk, l.npa_date,
       round(g.lgd_real, 2) AS product_realised_lgd, g.n AS product_resolved_defaults,
       'realised loss after default above the model LGD for the product' AS reason,
       CASE WHEN g.lgd_real - g.lgd_model > {{lgd_gap_points}} THEN 'High' ELSE 'Medium' END AS severity
FROM l JOIN g USING (product_code)
WHERE l.lgd_real - l.lgd_model > {{lgd_gap_points}}
