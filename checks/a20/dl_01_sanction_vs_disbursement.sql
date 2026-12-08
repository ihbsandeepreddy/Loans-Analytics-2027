-- DL-01 Sanction vs Disbursement: disbursement before sanction (High), and sanctions
-- disbursed after a long gap (stale sanction, Low).
-- requires: loan_master
-- param stale_sanction_days = 90
SELECT lan AS entity_id, sanction_date, disbursement_date,
       days(sanction_date, disbursement_date) AS gap_days,
       CASE WHEN disbursement_date < sanction_date THEN 'disbursed before sanction'
            ELSE 'stale sanction: disbursed ' || days(sanction_date, disbursement_date) || ' days after sanction' END AS reason,
       CASE WHEN disbursement_date < sanction_date THEN 'High' ELSE 'Low' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM v_loan
WHERE disbursement_date < sanction_date
   OR days(sanction_date, disbursement_date) > {{stale_sanction_days}}
