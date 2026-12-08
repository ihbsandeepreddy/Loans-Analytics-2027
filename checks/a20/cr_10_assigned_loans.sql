-- CR-10 Assigned Loans: loans assigned / securitised carried in the EAD on or after the
-- assignment date above the retained share.
-- requires: ead, assignment_register
SELECT e.lan AS entity_id, e.tape AS as_on_date, a.assignment_date, a.retained_pct,
       round(a.outstanding_principal * coalesce({{retained_share_pct}}, a.retained_pct, 0) / 100, 2)
         AS expected,
       e.outstanding_principal AS actual,
       e.outstanding_principal - a.outstanding_principal * coalesce({{retained_share_pct}}, a.retained_pct, 0) / 100
         AS difference,
       e.outstanding_principal AS amount_at_risk,
       'assigned on ' || a.assignment_date || ', carried on book above the retained share' AS reason,
       e._row_no AS source_row_no
FROM v_ead e JOIN silver_assignment_register a USING (lan)
WHERE e.tape >= a.assignment_date
  AND e.outstanding_principal > a.outstanding_principal * coalesce({{retained_share_pct}}, a.retained_pct, 0) / 100 + 1
