-- NP-19 Stage 3 with no provision: Stage 3 / NPA loans with zero or blank provision.
-- requires: ead
SELECT lan AS entity_id, tape AS as_on_date, stage, npa_flag, provision_amount AS actual,
       ead_amount, provision_amount AS amount_at_risk, ead_amount AS exposure, _row_no AS source_row_no
FROM v_ead WHERE (stage = 'STAGE3' OR npa_flag) AND coalesce(provision_amount, 0) <= 0
