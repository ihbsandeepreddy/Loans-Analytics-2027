-- IP-01 Process Mining: each loan's events against the standard path (application, KYC,
-- credit approval, agreement, disbursement). Loans disbursed before approval or before the
-- agreement, with steps out of order, skipped or repeated, or with an application-to-
-- disbursement cycle shorter than min_cycle_hours or longer than max_cycle_days, are listed.
-- requires: event_log
-- param min_cycle_hours = 1
-- param max_cycle_days = 180
WITH ev AS (
  SELECT lan, event_name, event_timestamp, approval_timestamp, _row_no,
         CASE event_name WHEN 'APPLICATION_CREATED' THEN 1 WHEN 'KYC_VERIFIED' THEN 2 WHEN 'CREDIT_APPROVED' THEN 3
                         WHEN 'AGREEMENT_SIGNED' THEN 4 WHEN 'DISBURSED' THEN 5 END AS step
  FROM silver_event_log),
o AS (SELECT *, lag(step) OVER (PARTITION BY lan ORDER BY event_timestamp, step) AS prev_step FROM ev),
l AS (
  SELECT lan, min(_row_no) AS row_no,
         min(event_timestamp) FILTER (WHERE step = 1) AS t_app, min(event_timestamp) FILTER (WHERE step = 3) AS t_appr,
         min(event_timestamp) FILTER (WHERE step = 4) AS t_agr, min(event_timestamp) FILTER (WHERE step = 5) AS t_disb,
         max(approval_timestamp) AS approved_at,
         count(*) FILTER (WHERE prev_step > step) AS out_of_order, count(*) - count(DISTINCT step) AS repeated,
         list(DISTINCT step) AS steps
  FROM o GROUP BY 1),
x AS (
  SELECT *, list_filter([
      CASE WHEN t_disb IS NOT NULL AND (t_disb < coalesce(t_appr, approved_at) OR t_disb < approved_at) THEN 'disbursed before credit approval' END,
      CASE WHEN t_disb IS NOT NULL AND t_agr IS NOT NULL AND t_disb < t_agr THEN 'disbursed before the agreement was signed' END,
      CASE WHEN out_of_order > 0 THEN 'steps out of order' END,
      CASE WHEN t_disb IS NOT NULL AND len(steps) < 5 THEN 'steps skipped: ' || (5 - len(steps)) END,
      CASE WHEN repeated > 0 THEN 'steps repeated' END,
      CASE WHEN date_diff('minute', t_app, t_disb) < {{min_cycle_hours}} * 60 THEN 'application to disbursement in under ' || {{min_cycle_hours}} || ' hour(s)' END,
      CASE WHEN date_diff('day', t_app, t_disb) > {{max_cycle_days}} THEN 'application to disbursement over ' || {{max_cycle_days}} || ' days' END],
      lambda v: v IS NOT NULL) AS issues
  FROM l)
SELECT lan AS entity_id, t_app AS applied_at, coalesce(t_appr, approved_at) AS approved_at, t_disb AS disbursed_at,
       round(date_diff('minute', t_app, t_disb) / 60.0, 1) AS cycle_hours, array_to_string(issues, '; ') AS reason,
       CASE WHEN list_contains(issues, 'disbursed before credit approval') OR list_contains(issues, 'disbursed before the agreement was signed')
            THEN 'High' ELSE 'Medium' END AS severity, row_no AS source_row_no
FROM x WHERE len(issues) > 0
