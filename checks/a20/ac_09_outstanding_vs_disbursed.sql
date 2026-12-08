-- AC-09 Outstanding vs Disbursed: outstanding principal above the disbursed amount.
-- requires: ead
-- param tolerance_abs = 1
SELECT lan AS entity_id, tape AS as_on_date, disbursed_amount AS expected,
       outstanding_principal AS actual, outstanding_principal - disbursed_amount AS difference,
       outstanding_principal AS amount_at_risk, _row_no AS source_row_no
FROM v_ead WHERE outstanding_principal > disbursed_amount + {{tolerance_abs}}
