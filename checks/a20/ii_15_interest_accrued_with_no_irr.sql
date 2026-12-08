-- II-15 Interest Accrued with No IRR: interest booked while the ROI is blank or zero.
-- requires: interest_file
SELECT i.lan AS entity_id, i.tape AS as_on_date, i.roi_pct, l.roi_pct AS loan_master_roi,
       i.interest_income AS amount_at_risk, i._row_no AS source_row_no
FROM v_int i LEFT JOIN v_loan l USING (lan)
WHERE i.interest_income > 0 AND (coalesce(i.roi_pct, 0) = 0 OR coalesce(l.roi_pct, 0) = 0)
