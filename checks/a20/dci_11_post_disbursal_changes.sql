-- DCI-11 Post-disbursal Changes: changes in the change log after disbursement. A change
-- with no checker, or made and approved by the same user, is High; approved changes to
-- ROI, tenure, EMI or due date are listed (Low) to test their effect on interest and DPD.
-- requires: audit_trail_change_log
SELECT c.lan AS entity_id, c.field_changed, c.change_date, c.old_value AS expected,
       c.new_value AS actual, c.maker_id, c.checker_id,
       CASE WHEN c.checker_id IS NULL THEN 'no checker approval'
            WHEN c.checker_id = c.maker_id THEN 'maker approved own change'
            ELSE 'key term changed after disbursement' END AS reason,
       CASE WHEN c.checker_id IS NULL OR c.checker_id = c.maker_id THEN 'High' ELSE 'Low' END
         AS severity,
       c._row_no AS source_row_no, c._load_id AS source_load_id
FROM silver_audit_trail_change_log c LEFT JOIN v_loan l USING (lan)
WHERE (l.disbursement_date IS NULL OR c.change_date >= l.disbursement_date)
  AND (c.checker_id IS NULL OR c.checker_id = c.maker_id
       OR regexp_matches(upper(c.field_changed), 'ROI|RATE|TENURE|EMI|DUE'))
