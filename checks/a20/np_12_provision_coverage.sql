-- NP-12 Provision Coverage: per LAN, provision = EAD x scenario-weighted PD x LGD of the
-- ECL Model for its stage and product. Flags loans whose provision differs; coverage by
-- stage and product is in the dashboard. A difference must exceed both tolerance_abs and
-- tolerance_pct of the expected provision (client files often round PD / LGD to 2 dp).
-- A provision carried unchanged from the previous tape while the EAD moved is also flagged.
-- requires: ead, ecl_model
-- param tolerance_abs = 1
-- param tolerance_pct = 0.5
WITH m AS (
  SELECT stage, product_code, sum(pd_pct * scenario_weight_pct) / 100 AS pd_w, max(lgd_pct) AS lgd
  FROM silver_ecl_model GROUP BY ALL)
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.stage, e.product_code,
       round(e.ead_amount * m.pd_w * m.lgd / 10000, 2) AS expected, e.provision_amount AS actual,
       e.provision_amount - round(e.ead_amount * m.pd_w * m.lgd / 10000, 2) AS difference,
       e.ead_amount AS amount_at_risk, e._row_no AS source_row_no
FROM v_ead e JOIN m ON m.stage = e.stage AND m.product_code = e.product_code
WHERE abs(coalesce(e.provision_amount, 0) - e.ead_amount * m.pd_w * m.lgd / 10000) > {{tolerance_abs}}
  AND abs(coalesce(e.provision_amount, 0) - e.ead_amount * m.pd_w * m.lgd / 10000)
      > abs(e.ead_amount * m.pd_w * m.lgd / 10000) * {{tolerance_pct}} / 100
UNION ALL
SELECT e.lan, e.tape, e.stage, e.product_code, NULL, e.provision_amount, NULL, e.ead_amount, e._row_no
FROM v_ead e JOIN v_tapes t ON t.tape = e.tape JOIN v_ead p ON p.lan = e.lan AND p.tape = t.prev_tape
WHERE e.provision_amount = p.provision_amount AND e.provision_amount <> 0
  AND abs(e.ead_amount - p.ead_amount) > {{tolerance_abs}}
