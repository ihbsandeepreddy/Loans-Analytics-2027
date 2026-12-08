-- CT-04 Closure Cut-off: loans closed in the last cutoff_window_days of the period whose NOC
-- is dated after the period end (Low, a listing), and closures dated after the period end that the
-- period-end tape already shows as closed (High).
-- requires: closed_loan_list, ead
WITH e AS (SELECT lan, loan_status, outstanding_principal FROM v_ead WHERE tape = {{as_on_date}})
SELECT c.lan AS entity_id, c.closure_date, c.noc_date, e.loan_status AS period_end_status,
       c.outstanding_at_closure AS amount_at_risk,
       CASE WHEN c.closure_date > {{period_end}} THEN 'closed after the period end but closed on the tape'
            ELSE 'NOC after the period end' END AS reason,
       CASE WHEN c.closure_date > {{period_end}} THEN 'High' ELSE 'Low' END AS severity,
       c._row_no AS source_row_no, c._load_id AS source_load_id
FROM silver_closed_loan_list c LEFT JOIN e USING (lan)
WHERE (c.closure_date BETWEEN {{period_end}} - to_days(CAST({{cutoff_window_days}} AS INTEGER)) AND {{period_end}}
       AND c.noc_date > {{period_end}})
   OR (c.closure_date > {{period_end}} AND upper(coalesce(e.loan_status, '')) = 'CLOSED')
