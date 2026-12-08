-- DL-13 Holiday Disbursements: disbursement or bank debit dated on a Sunday or a
-- national bank holiday (holiday calendar rows for ALL states).
-- requires: disbursement_report
WITH h AS (SELECT DISTINCT holiday_date FROM silver_holiday_calendar
           WHERE upper(coalesce(state, 'ALL')) IN ('ALL', 'NATIONAL'))
SELECT lan AS entity_id, disbursement_date, bank_debit_date, disbursed_amount,
       concat_ws('; ',
         CASE WHEN dayofweek(disbursement_date) = 0 THEN 'disbursed on a Sunday' END,
         CASE WHEN disbursement_date IN (SELECT holiday_date FROM h) THEN 'disbursed on a bank holiday' END,
         CASE WHEN dayofweek(bank_debit_date) = 0 THEN 'bank debit on a Sunday' END,
         CASE WHEN bank_debit_date IN (SELECT holiday_date FROM h) THEN 'bank debit on a bank holiday' END)
         AS reason,
       _row_no AS source_row_no
FROM silver_disbursement_report
WHERE dayofweek(disbursement_date) = 0 OR disbursement_date IN (SELECT holiday_date FROM h)
   OR dayofweek(bank_debit_date) = 0 OR bank_debit_date IN (SELECT holiday_date FROM h)
