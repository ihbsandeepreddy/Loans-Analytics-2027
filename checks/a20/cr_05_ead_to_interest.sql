-- CR-05 EAD to Interest: LANs with outstanding in the EAD and no Interest File row for
-- the same tape, and Interest File rows with no EAD row.
-- requires: ead, interest_file
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.outstanding_principal AS amount_at_risk,
       'outstanding in EAD, no interest booked' AS reason, e._row_no AS source_row_no
FROM v_ead e ANTI JOIN v_int i ON i.lan = e.lan AND i.tape = e.tape
WHERE e.outstanding_principal > 0
UNION ALL
SELECT i.lan, i.tape, i.interest_income, 'in Interest File, not in EAD', i._row_no
FROM v_int i ANTI JOIN v_ead e ON i.lan = e.lan AND i.tape = e.tape
WHERE i.tape IN (SELECT tape FROM v_tapes)
