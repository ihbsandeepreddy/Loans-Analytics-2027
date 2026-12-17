-- IP-03 Segregation of Duties: journals whose maker is also the checker; entries made by a
-- user after their exit date or while inactive; generic or shared user IDs (matching
-- generic_user_pattern); and loans where one user both approved credit and disbursed.
-- requires: gl_journals_transaction_log
-- param generic_user_pattern = '(?i)^(admin|system|sys|test|user|batch|guest|temp)'
WITH j AS (SELECT voucher_no, entry_date, maker_id, checker_id, transaction_amount, lan, _row_no FROM silver_gl_journals_transaction_log),
hr AS (SELECT maker_id, max(exit_date) AS exit_date, any_value(user_status) AS user_status FROM silver_hr_master GROUP BY 1),
x AS (
  SELECT j.*, h.exit_date, h.user_status, hc.exit_date AS checker_exit
  FROM j LEFT JOIN hr h ON h.maker_id = j.maker_id LEFT JOIN hr hc ON hc.maker_id = j.checker_id),
ev AS (
  SELECT lan, max(maker_id) FILTER (WHERE event_name = 'CREDIT_APPROVED') AS approver,
         max(maker_id) FILTER (WHERE event_name = 'DISBURSED') AS disburser, min(_row_no) AS row_no
  FROM silver_event_log GROUP BY 1)
SELECT voucher_no AS entity_id, 'transaction' AS entity_type, voucher_no, maker_id, checker_id, entry_date,
       transaction_amount AS amount_at_risk,
       array_to_string(list_filter([
         CASE WHEN maker_id = checker_id THEN 'maker and checker are the same user' END,
         CASE WHEN exit_date IS NOT NULL AND entry_date > exit_date THEN 'entry made after the maker''s exit date' END,
         CASE WHEN exit_date IS NULL AND upper(coalesce(user_status, '')) IN ('INACTIVE', 'EXITED', 'DISABLED') THEN 'entry made by an inactive user' END,
         CASE WHEN checker_exit IS NOT NULL AND entry_date > checker_exit THEN 'checked by a user after their exit date' END,
         CASE WHEN regexp_matches(coalesce(maker_id, ''), {{generic_user_pattern}}) OR regexp_matches(coalesce(checker_id, ''), {{generic_user_pattern}})
              THEN 'generic or shared user ID' END], lambda v: v IS NOT NULL), '; ') AS reason,
       'High' AS severity, _row_no AS source_row_no
FROM x
WHERE maker_id = checker_id OR (exit_date IS NOT NULL AND entry_date > exit_date)
   OR (exit_date IS NULL AND upper(coalesce(user_status, '')) IN ('INACTIVE', 'EXITED', 'DISABLED'))
   OR (checker_exit IS NOT NULL AND entry_date > checker_exit)
   OR regexp_matches(coalesce(maker_id, ''), {{generic_user_pattern}}) OR regexp_matches(coalesce(checker_id, ''), {{generic_user_pattern}})
UNION ALL
SELECT lan, 'lan', NULL, approver, disburser, NULL, NULL, 'one user approved credit and disbursed the loan', 'High', row_no
FROM ev WHERE approver IS NOT NULL AND approver = disburser
