-- CR-02 EAD to Disbursement: LANs in the EAD with no Loan Master record, and loans in the
-- EAD disbursed within the period with no Disbursement Report record (possible
-- non-existent loans).
-- requires: ead, loan_master
SELECT lan AS entity_id, tape AS as_on_date, outstanding_principal AS amount_at_risk,
       'LAN in EAD not in Loan Master' AS reason, _row_no AS source_row_no,
       _load_id AS source_load_id
FROM v_ead WHERE lan NOT IN (SELECT lan FROM v_loan)
UNION ALL
SELECT lan, min(tape), max(outstanding_principal),
       'disbursed in the period but not in the Disbursement Report', min(_row_no), NULL
FROM v_ead
WHERE disbursement_date BETWEEN {{period_start}} AND {{period_end}}
  AND (SELECT count(*) FROM silver_disbursement_report) > 0
  AND lan IN (SELECT lan FROM v_loan)
  AND lan NOT IN (SELECT lan FROM silver_disbursement_report WHERE lan IS NOT NULL)
GROUP BY lan
