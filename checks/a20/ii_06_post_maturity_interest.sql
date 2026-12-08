-- II-06 Post-maturity Interest: interest accrued for a month that starts after the
-- maturity date, on loans still on the books.
-- requires: interest_file, loan_master
-- param tolerance_abs = 1
SELECT i.lan AS entity_id, i.tape AS as_on_date, l.maturity_date, i.interest_accrued AS actual,
       0 AS expected, i.interest_accrued AS difference, e.outstanding_principal AS amount_at_risk,
       e.dpd, e.npa_flag, i._row_no AS source_row_no
FROM v_int i JOIN v_loan l USING (lan) LEFT JOIN v_ead e ON e.lan = i.lan AND e.tape = i.tape
WHERE l.maturity_date <= last_day(i.tape - INTERVAL 1 MONTH)
  AND coalesce(i.interest_accrued, i.interest_income) > i.interest_collected + {{tolerance_abs}}
