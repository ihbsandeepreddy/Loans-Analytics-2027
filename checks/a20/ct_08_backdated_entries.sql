-- CT-08 Backdated Entries: transactions entered after their value date. Entries crossing
-- the period end (value date in the period, entered after it) or backdated by more than
-- backdate_days are High; other backdating Medium.
-- requires: gl_journals_transaction_log
-- param backdate_days = 3
SELECT voucher_no AS entity_id, 'transaction' AS entity_type, lan, gl_code, transaction_type, maker_id,
       value_date, CAST(entry_date AS DATE) AS entry_date, days(value_date, CAST(entry_date AS DATE)) AS days_backdated,
       abs(transaction_amount) AS amount_at_risk,
       CASE WHEN value_date <= {{period_end}} AND CAST(entry_date AS DATE) > {{period_end}}
            THEN 'entered after the period end for a value date in the period'
            ELSE 'entered after its value date' END AS reason,
       CASE WHEN (value_date <= {{period_end}} AND CAST(entry_date AS DATE) > {{period_end}})
                 OR days(value_date, CAST(entry_date AS DATE)) > {{backdate_days}} THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM silver_gl_journals_transaction_log
WHERE CAST(entry_date AS DATE) > value_date
