-- DL-08 EMI Due Day: the due day of month must not change during the loan unless the
-- change log records a due-date change.
-- requires: repayment_schedule
WITH s AS (
  SELECT lan, day(due_date) AS d, count(*) AS n, min(instalment_no) AS first_no
  FROM silver_repayment_schedule GROUP BY lan, day(due_date)),
m AS (SELECT lan, count(*) AS days_used, arg_max(d, n) AS usual_day, list(d ORDER BY d) AS days_seen
      FROM s GROUP BY lan)
SELECT lan AS entity_id, usual_day AS expected, CAST(days_seen AS VARCHAR) AS actual,
       'due day changes within the schedule' AS reason
FROM m
WHERE days_used > 1
  AND NOT EXISTS (SELECT 1 FROM silver_audit_trail_change_log c
                  WHERE c.lan = m.lan AND regexp_matches(upper(c.field_changed), 'DUE'))
