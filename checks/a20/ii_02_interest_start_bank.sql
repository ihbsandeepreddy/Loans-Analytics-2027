-- II-02 Interest Start Bank: interest should start on the date the bank account was
-- debited. List LANs whose interest start date is earlier or later, with the interest
-- impact (disbursed x ROI x days / 365).
-- requires: disbursement_report, loan_master
-- param tolerance_abs = 1
WITH d AS (
  SELECT d.lan, min(coalesce(b.txn_date, d.bank_debit_date)) AS bank_date
  FROM silver_disbursement_report d LEFT JOIN silver_bank_statement b
    ON b.utr_no = d.utr_no AND b.debit_amount > 0
  WHERE coalesce(d.tranche_no, 1) = 1 GROUP BY d.lan)
SELECT l.lan AS entity_id, d.bank_date AS expected, l.interest_start_date AS actual,
       days(l.interest_start_date, d.bank_date) AS days_affected,
       round(l.disbursed_amount * l.roi_pct / 100 * days(l.interest_start_date, d.bank_date) / 365, 2) AS difference,
       l.disbursed_amount AS amount_at_risk,
       CASE WHEN l.interest_start_date < d.bank_date THEN 'interest starts before the bank debit'
            ELSE 'interest starts after the bank debit' END AS reason
FROM v_loan l JOIN d USING (lan)
WHERE l.interest_start_date IS DISTINCT FROM d.bank_date
  AND abs(l.disbursed_amount * l.roi_pct / 100 * days(l.interest_start_date, d.bank_date) / 365) > {{tolerance_abs}}
