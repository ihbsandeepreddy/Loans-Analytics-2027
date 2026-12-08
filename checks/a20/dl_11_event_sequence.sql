-- DL-11 Event Sequence: write-off after the NPA date, NPA date after disbursement,
-- repossession after the first NPA date.
-- requires: write_off_register, loan_master
WITH first_npa AS (SELECT lan, min(npa_date) AS npa_date FROM v_npa WHERE npa_date IS NOT NULL GROUP BY lan)
SELECT w.lan AS entity_id, l.disbursement_date, w.npa_date, w.write_off_date,
       NULL::DATE AS repossession_date,
       CASE WHEN w.write_off_date <= w.npa_date THEN 'write-off on or before NPA date'
            ELSE 'NPA date on or before disbursement' END AS reason,
       w.write_off_amount AS amount_at_risk, w._row_no AS source_row_no
FROM silver_write_off_register w LEFT JOIN v_loan l USING (lan)
WHERE w.write_off_date <= w.npa_date OR w.npa_date <= l.disbursement_date
UNION ALL
SELECT r.lan, l.disbursement_date, coalesce(w.npa_date, f.npa_date), NULL, r.repossession_date,
       'repossession on or before NPA date', r.outstanding_principal, r._row_no
FROM silver_repossession_register r LEFT JOIN v_loan l USING (lan)
LEFT JOIN silver_write_off_register w USING (lan) LEFT JOIN first_npa f USING (lan)
WHERE r.repossession_date <= coalesce(w.npa_date, f.npa_date)
