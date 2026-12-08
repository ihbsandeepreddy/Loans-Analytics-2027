-- CR-09 Write-off Match: written-off LANs still carried in an EAD on or after the
-- write-off date.
-- requires: write_off_register, ead
SELECT e.lan AS entity_id, e.tape AS as_on_date, w.write_off_date,
       e.outstanding_principal AS amount_at_risk,
       'written off on ' || w.write_off_date || ' but in the live EAD' AS reason,
       e._row_no AS source_row_no, e._load_id AS source_load_id
FROM v_ead e JOIN silver_write_off_register w USING (lan)
WHERE e.tape >= w.write_off_date
