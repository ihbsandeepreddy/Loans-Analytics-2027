-- NP-22 Provision Fell While DPD / Stage Worsened: between consecutive tapes, the
-- provision rate (provision / EAD) fell while DPD rose or the stage worsened.
-- requires: ead
WITH e AS (
  SELECT lan, tape, dpd, stage, provision_amount, ead_amount, _row_no,
         provision_amount / nullif(ead_amount, 0) AS rate,
         lag(provision_amount / nullif(ead_amount, 0)) OVER w AS prev_rate,
         lag(provision_amount) OVER w AS prev_provision, lag(dpd) OVER w AS prev_dpd, lag(stage) OVER w AS prev_stage
  FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape))
SELECT lan AS entity_id, tape AS as_on_date, prev_provision AS expected, provision_amount AS actual,
       provision_amount - prev_provision AS difference, prev_dpd, dpd, prev_stage, stage,
       round(prev_rate * 100, 4) AS prev_rate_pct, round(rate * 100, 4) AS rate_pct,
       provision_amount AS amount_at_risk, _row_no AS source_row_no
FROM e
WHERE prev_rate IS NOT NULL AND rate < prev_rate - 0.0001 AND provision_amount < prev_provision
  AND (dpd > prev_dpd OR stage > prev_stage)
