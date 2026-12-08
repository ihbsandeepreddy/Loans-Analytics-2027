-- CL-06 NOC Timing: NOC missing or dated before closure (High), and original documents
-- released more than document_release_days after closure (compensation payable) or not yet
-- released at the period end beyond that limit (Medium).
-- requires: closed_loan_list
SELECT lan AS entity_id, closure_date, noc_date, doc_release_date,
       days(closure_date, coalesce(doc_release_date, {{period_end}})) AS release_days,
       CASE WHEN noc_date IS NULL THEN 'closed loan without NOC'
            WHEN noc_date < closure_date THEN 'NOC issued before closure'
            WHEN doc_release_date IS NULL THEN 'documents not released'
            ELSE 'documents released late' END AS reason,
       CASE WHEN noc_date IS NULL OR noc_date < closure_date THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_closed_loan_list
WHERE noc_date IS NULL OR noc_date < closure_date
   OR days(closure_date, coalesce(doc_release_date, {{period_end}})) > {{document_release_days}}
