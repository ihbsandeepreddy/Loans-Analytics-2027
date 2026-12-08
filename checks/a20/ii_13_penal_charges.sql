-- II-13 Penal Charges: penal charges must be levied as charges, never added to interest
-- or capitalised (RBC). Flags penal charges booked in the Interest File, and penal charges
-- on receipts of loans with nothing overdue.
-- requires: interest_file
SELECT i.lan AS entity_id, i.tape AS as_on_date, i.penal_charge_amount AS actual, 0 AS expected,
       i.penal_charge_amount AS amount_at_risk, 'penal charge booked as interest' AS reason,
       i._row_no AS source_row_no
FROM v_int i WHERE coalesce(i.penal_charge_amount, 0) > 0
UNION ALL
SELECT c.lan, last_day(c.receipt_date), c.penal_charge_amount, 0, c.penal_charge_amount,
       'penal charge with nothing overdue', c._row_no
FROM silver_collection_report c
LEFT JOIN v_ead e ON e.lan = c.lan AND e.tape = last_day(c.receipt_date - INTERVAL 1 MONTH)
WHERE coalesce(c.penal_charge_amount, 0) > 0 AND coalesce(e.overdue_amount, 0) <= 0
