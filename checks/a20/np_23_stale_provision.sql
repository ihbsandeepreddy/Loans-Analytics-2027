-- NP-23 Stale Provision: provision identical to the previous tape although EAD changed
-- (provision not refreshed).
-- requires: ead
-- param tolerance_abs = 1
WITH e AS (SELECT lan, tape, provision_amount, ead_amount, _row_no,
                  lag(provision_amount) OVER w AS prev_provision, lag(ead_amount) OVER w AS prev_ead
           FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape))
SELECT lan AS entity_id, tape AS as_on_date, prev_ead, ead_amount, provision_amount AS actual,
       ead_amount AS amount_at_risk, _row_no AS source_row_no
FROM e
WHERE provision_amount = prev_provision AND provision_amount > 0
  AND abs(ead_amount - prev_ead) > {{tolerance_abs}}
