-- BR-10 Cash Disbursements: every cash disbursement; cash_disbursement_limit_inr or more
-- (Income-tax Act s.269SS) is High, smaller ones Medium.
-- requires: disbursement_report
SELECT lan AS entity_id, disbursement_date, disbursement_mode,
       coalesce(net_disbursed_amount, disbursed_amount) AS actual, {{cash_disbursement_limit_inr}} AS expected,
       coalesce(net_disbursed_amount, disbursed_amount) AS amount_at_risk,
       CASE WHEN coalesce(net_disbursed_amount, disbursed_amount) >= {{cash_disbursement_limit_inr}}
            THEN 'cash disbursement at or above the s.269SS limit' ELSE 'cash disbursement' END AS reason,
       CASE WHEN coalesce(net_disbursed_amount, disbursed_amount) >= {{cash_disbursement_limit_inr}}
            THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_disbursement_report
WHERE upper(disbursement_mode) = 'CASH'
