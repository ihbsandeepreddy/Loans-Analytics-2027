-- DL-02 Application vs Sanction: sanction dated before the application.
-- requires: loan_master
SELECT lan AS entity_id, application_date, sanction_date,
       days(application_date, sanction_date) AS gap_days,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM v_loan WHERE sanction_date < application_date
