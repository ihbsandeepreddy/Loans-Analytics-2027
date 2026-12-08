-- DCI-09 Period Cut-off: disbursements dated outside the review period in the period's
-- Disbursement Report, and reports extracted at a different as-on date.
-- requires: disbursement_report
SELECT lan AS entity_id, 'lan' AS entity_type, 'disbursement_report' AS source_report,
       disbursement_date, disbursed_amount AS amount_at_risk,
       'disbursement dated outside ' || {{period_start}} || ' to ' || {{period_end}} AS reason,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_disbursement_report
WHERE disbursement_date < {{period_start}} OR disbursement_date > {{period_end}}
UNION ALL
SELECT report_name, 'report', 'data_extraction_log', as_on_date, NULL,
       'extracted at as-on date ' || as_on_date || ', period end is ' || {{period_end}},
       _row_no, _load_id
FROM silver_data_extraction_log
WHERE as_on_date IS DISTINCT FROM {{period_end}}
