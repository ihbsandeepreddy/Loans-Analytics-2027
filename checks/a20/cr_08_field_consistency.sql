-- CR-08 Field Consistency: per LAN, common fields in the EAD and the Disbursement Report
-- must agree with the Loan Master (customer, product, branch, ROI, sanction / disbursed
-- amount, disbursement date).
-- requires: loan_master
WITH e AS (
  SELECT e.lan, e.tape, 'ead' AS src, e._row_no,
         concat_ws(', ',
           CASE WHEN e.customer_id IS DISTINCT FROM l.customer_id THEN 'customer_id' END,
           CASE WHEN e.product_code IS DISTINCT FROM l.product_code THEN 'product_code' END,
           CASE WHEN e.branch_code IS DISTINCT FROM l.branch_code THEN 'branch_code' END,
           CASE WHEN e.roi_pct IS DISTINCT FROM l.roi_pct THEN 'roi_pct' END,
           CASE WHEN e.disbursed_amount IS DISTINCT FROM l.disbursed_amount THEN 'disbursed_amount' END,
           CASE WHEN e.disbursement_date IS DISTINCT FROM l.disbursement_date THEN 'disbursement_date' END)
           AS fields, l.sanction_amount
  FROM v_ead e JOIN v_loan l USING (lan)),
d AS (
  SELECT d.lan, NULL::DATE AS tape, 'disbursement_report' AS src, d._row_no,
         concat_ws(', ',
           CASE WHEN d.customer_id IS DISTINCT FROM l.customer_id THEN 'customer_id' END,
           CASE WHEN d.product_code IS DISTINCT FROM l.product_code THEN 'product_code' END,
           CASE WHEN d.branch_code IS DISTINCT FROM l.branch_code THEN 'branch_code' END,
           CASE WHEN d.sanction_amount IS DISTINCT FROM l.sanction_amount THEN 'sanction_amount' END,
           CASE WHEN d.tranche_no = 1 AND d.disbursement_date IS DISTINCT FROM l.disbursement_date
                THEN 'disbursement_date' END) AS fields, l.sanction_amount
  FROM silver_disbursement_report d JOIN v_loan l USING (lan))
SELECT lan AS entity_id, tape AS as_on_date, src AS source_report, fields AS fields_differing,
       sanction_amount AS amount_at_risk, _row_no AS source_row_no
FROM (SELECT * FROM e UNION ALL SELECT * FROM d) WHERE fields <> ''
