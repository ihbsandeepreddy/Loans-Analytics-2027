-- CT-01 Disbursement Cut-off: booking or system disbursement date in a different month from
-- the bank debit (High), the bank debit date not agreeing with the Bank Statement debit for
-- the UTR (Medium), and disbursements in the cutoff_window_days either side of the period
-- end whose three dates differ (Low).
-- requires: disbursement_report
WITH b AS (
  SELECT utr_no, min(coalesce(value_date, txn_date)) AS bank_date FROM silver_bank_statement
  WHERE coalesce(debit_amount, 0) > 0 AND utr_no IS NOT NULL GROUP BY utr_no),
d AS (
  SELECT d.*, b.bank_date FROM silver_disbursement_report d LEFT JOIN b USING (utr_no))
SELECT lan AS entity_id, disbursement_date, booking_date, bank_debit_date, bank_date AS bank_statement_date,
       disbursed_amount AS amount_at_risk,
       CASE WHEN date_trunc('month', coalesce(booking_date, disbursement_date)) <> date_trunc('month', bank_debit_date)
                 OR date_trunc('month', disbursement_date) <> date_trunc('month', bank_debit_date)
              THEN 'booked in a different month from the bank debit'
            WHEN bank_date IS NOT NULL AND bank_date <> bank_debit_date THEN 'bank debit date differs from the statement'
            ELSE 'dates differ near the period end' END AS reason,
       CASE WHEN date_trunc('month', coalesce(booking_date, disbursement_date)) <> date_trunc('month', bank_debit_date)
                 OR date_trunc('month', disbursement_date) <> date_trunc('month', bank_debit_date) THEN 'High'
            WHEN bank_date IS NOT NULL AND bank_date <> bank_debit_date THEN 'Medium' ELSE 'Low' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM d
WHERE bank_debit_date IS NOT NULL
  AND (date_trunc('month', coalesce(booking_date, disbursement_date)) <> date_trunc('month', bank_debit_date)
       OR date_trunc('month', disbursement_date) <> date_trunc('month', bank_debit_date)
       OR (bank_date IS NOT NULL AND bank_date <> bank_debit_date)
       OR (abs(days(disbursement_date, {{period_end}})) <= {{cutoff_window_days}}
           AND (booking_date IS DISTINCT FROM disbursement_date OR bank_debit_date <> disbursement_date)))
