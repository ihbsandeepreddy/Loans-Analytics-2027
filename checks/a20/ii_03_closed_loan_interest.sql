-- II-03 Closed Loan Interest: no interest may be booked in the Interest File for a tape on
-- or after the loan's closure date.
-- requires: closed_loan_list, interest_file
SELECT i.lan AS entity_id, i.tape AS as_on_date, c.closure_date, i.interest_income AS actual,
       0 AS expected, i.interest_income AS difference, i.interest_income AS amount_at_risk,
       i._row_no AS source_row_no
FROM v_int i JOIN silver_closed_loan_list c USING (lan)
WHERE i.tape >= c.closure_date
