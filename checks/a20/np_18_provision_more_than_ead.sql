-- NP-18 Provision more than EAD.
-- requires: ead
-- param tolerance_abs = 1
SELECT lan AS entity_id, tape AS as_on_date, ead_amount AS expected, provision_amount AS actual,
       provision_amount - ead_amount AS difference, stage, ead_amount AS amount_at_risk, _row_no AS source_row_no
FROM v_ead WHERE provision_amount > ead_amount + {{tolerance_abs}}
