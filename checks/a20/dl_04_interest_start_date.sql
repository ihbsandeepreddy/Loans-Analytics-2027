-- DL-04 Interest Start Date: interest must run from the actual disbursement date (SMS
-- paras 7(1)-(4)). List loans whose interest start date differs, with the days and the
-- interest affected (disbursed x ROI x days / 365).
-- requires: loan_master
SELECT lan AS entity_id, disbursement_date AS expected, interest_start_date AS actual,
       days(interest_start_date, disbursement_date) AS days_affected,
       round(disbursed_amount * roi_pct / 100 * days(interest_start_date, disbursement_date) / 365, 2)
         AS difference,
       disbursed_amount AS amount_at_risk,
       CASE WHEN interest_start_date < disbursement_date THEN 'interest charged before disbursement'
            ELSE 'interest start after disbursement' END AS reason,
       CASE WHEN interest_start_date < disbursement_date THEN 'High' ELSE 'Low' END AS severity,
       _row_no AS source_row_no
FROM v_loan
WHERE interest_start_date IS DISTINCT FROM disbursement_date
  AND interest_start_date IS NOT NULL AND disbursement_date IS NOT NULL
