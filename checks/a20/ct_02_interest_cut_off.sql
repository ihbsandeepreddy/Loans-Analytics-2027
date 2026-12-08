-- CT-02 Interest Cut-off: each Interest File run must accrue to the month end: accrual
-- days from the previous month end (or the interest start date, inclusive) to the run date,
-- and to the closure date for loans closed in the month.
-- requires: interest_file, loan_master
WITH i AS (
  SELECT i.lan, coalesce(i.as_on_date, i._tape_date) AS tape, i.accrual_days, i.accrued_interest, i.interest_income,
         coalesce(l.interest_start_date, l.disbursement_date) AS start_date, c.closure_date, i._row_no, i._load_id
  FROM silver_interest_file i JOIN v_loan l USING (lan)
  LEFT JOIN silver_closed_loan_list c USING (lan)),
x AS (
  SELECT *, days(greatest(last_day(tape - INTERVAL 1 MONTH), start_date - 1),
                 CASE WHEN closure_date BETWEEN last_day(tape - INTERVAL 1 MONTH) + 1 AND tape
                      THEN closure_date ELSE tape END) AS expected_days
  FROM i)
SELECT lan || '|' || CAST(tape AS VARCHAR) AS entity_id, 'loan_month' AS entity_type, lan, tape AS as_on_date,
       expected_days AS expected, accrual_days AS actual, accrual_days - expected_days AS difference,
       abs(coalesce(interest_income, accrued_interest, 0)) AS amount_at_risk,
       CASE WHEN accrual_days < expected_days THEN 'accrual stops before the month end'
            ELSE 'accrual runs past the month end or closure' END AS reason,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM x
WHERE accrual_days IS NOT NULL AND accrual_days <> expected_days
