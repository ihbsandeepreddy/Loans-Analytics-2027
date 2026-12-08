-- DL-10 NPA Date: for NPA loans the NPA date must exist, fall after the first EMI date and
-- not after the tape, and DPD at the tape cannot exceed (tape - NPA date) + 91: a higher
-- DPD means the loan crossed 90 days earlier than its NPA date (tagged late, IRACP).
-- requires: npa_report, loan_master
-- param npa_dpd_threshold = 90
SELECT n.lan AS entity_id, n.tape AS as_on_date, n.npa_date, n.dpd AS actual,
       days(n.npa_date, n.tape) + {{npa_dpd_threshold}} + 1 AS expected,
       n.dpd - (days(n.npa_date, n.tape) + {{npa_dpd_threshold}} + 1) AS days_late,
       concat_ws('; ',
         CASE WHEN n.npa_date IS NULL THEN 'NPA with no NPA date' END,
         CASE WHEN n.npa_date <= l.first_emi_date THEN 'NPA date on or before first EMI' END,
         CASE WHEN n.npa_date > n.tape THEN 'NPA date after the tape' END,
         CASE WHEN n.dpd > days(n.npa_date, n.tape) + {{npa_dpd_threshold}} + 1 THEN 'NPA tagged late' END)
         AS reason,
       n.outstanding_principal AS amount_at_risk, n._row_no AS source_row_no
FROM v_npa n LEFT JOIN v_loan l USING (lan)
WHERE n.npa_flag AND (n.npa_date IS NULL OR n.npa_date <= l.first_emi_date OR n.npa_date > n.tape
                      OR n.dpd > days(n.npa_date, n.tape) + {{npa_dpd_threshold}} + 1)
