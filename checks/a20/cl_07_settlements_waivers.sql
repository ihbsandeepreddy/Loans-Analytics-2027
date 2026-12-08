-- CL-07 Settlements/Waivers: one-time settlements and waivers. No approval reference is
-- High; settlement + waiver not equal to the outstanding at closure is Medium. Every
-- settlement is listed (Low) so the approved amount can be agreed to the approval note.
-- requires: closed_loan_list
-- param tolerance_abs = 1
SELECT lan AS entity_id, closure_date, closure_type, approval_ref,
       outstanding_at_closure AS expected,
       coalesce(settlement_amount, 0) + coalesce(waiver_amount, 0) AS actual,
       outstanding_at_closure - coalesce(settlement_amount, 0) - coalesce(waiver_amount, 0) AS difference,
       settlement_amount, waiver_amount, coalesce(waiver_amount, 0) AS amount_at_risk,
       CASE WHEN approval_ref IS NULL THEN 'settlement / waiver without approval reference'
            WHEN abs(outstanding_at_closure - coalesce(settlement_amount, 0) - coalesce(waiver_amount, 0))
                 > {{tolerance_abs}} THEN 'settlement + waiver differs from the outstanding'
            ELSE 'settlement to agree to approval' END AS reason,
       CASE WHEN approval_ref IS NULL THEN 'High'
            WHEN abs(outstanding_at_closure - coalesce(settlement_amount, 0) - coalesce(waiver_amount, 0))
                 > {{tolerance_abs}} THEN 'Medium' ELSE 'Low' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_closed_loan_list
WHERE closure_type = 'SETTLEMENT' OR coalesce(waiver_amount, 0) > 0
