-- DS-03 Schedule III Classification (Division III): loans by security (secured by tangible
-- assets, unsecured), and by borrower type, at amortised cost net of impairment, recomputed
-- for agreement to the note (Low). Loans with no security type are listed.
-- requires: ead, loan_master
WITH x AS (
  SELECT e.lan, e.outstanding_principal, e.provision_amount, m.security_type, m.borrower_type, e._row_no
  FROM v_ead e JOIN v_loan m USING (lan) WHERE e.tape = {{as_on_date}})
SELECT CASE WHEN upper(coalesce(security_type, '')) IN ('', 'UNSECURED') THEN 'Unsecured' ELSE 'Secured by tangible assets' END
         || ' | ' || coalesce(borrower_type, 'unknown') AS entity_id,
       'portfolio' AS entity_type, sum(outstanding_principal) AS actual, sum(provision_amount) AS impairment,
       sum(outstanding_principal) - sum(provision_amount) AS net_carrying, count(*) AS loans,
       sum(outstanding_principal) AS amount_at_risk,
       'Schedule III classification recomputed: agree to the loans note' AS reason, 'Low' AS severity, NULL AS source_row_no
FROM x GROUP BY 1
UNION ALL
SELECT lan, 'lan', outstanding_principal, provision_amount, NULL, NULL, outstanding_principal,
       'loan has no security type, so cannot be classified secured or unsecured', 'Medium', _row_no
FROM x WHERE security_type IS NULL OR security_type = ''
