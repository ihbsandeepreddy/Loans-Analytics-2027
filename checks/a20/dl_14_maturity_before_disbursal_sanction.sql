-- DL-14 Maturity Before Disbursal / Sanction.
-- requires: loan_master
SELECT lan AS entity_id, sanction_date, disbursement_date, maturity_date,
       _row_no AS source_row_no
FROM v_loan WHERE maturity_date <= disbursement_date OR maturity_date <= sanction_date
