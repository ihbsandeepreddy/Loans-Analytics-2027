-- RE-05 Legal Recovery and Limitation: NPA loans with no legal action legal_action_days after
-- the NPA date, and loans whose limitation period (limitation_years from the last
-- acknowledgement of debt, Limitation Act Art. 19 / s.18) has run out or ends within
-- warning_days. Recoveries by legal route are listed for the working paper.
-- requires: npa_report
-- param limitation_years = 3
-- param legal_action_days = 180
-- param warning_days = 180
WITH npa AS (
  SELECT lan, min(npa_date) AS npa_date, arg_max(outstanding_principal, coalesce(as_on_date, _tape_date)) AS pos, min(_row_no) AS row_no
  FROM silver_npa_report WHERE npa_date IS NOT NULL AND coalesce(npa_flag, true) GROUP BY 1),
live AS (SELECT lan FROM v_ead WHERE tape = {{as_on_date}} AND coalesce(npa_flag, false)),
lt AS (SELECT * FROM silver_legal_tracker),
lim AS (SELECT lt.*, lt.last_acknowledgement_date + INTERVAL ({{limitation_years}}) YEAR AS limit_date FROM lt WHERE last_acknowledgement_date IS NOT NULL),
rt AS (SELECT legal_status, count(*) AS n, sum(coalesce(recovery_amount, 0)) AS rec FROM lt GROUP BY 1)
SELECT n.lan AS entity_id, 'lan' AS entity_type, n.npa_date, NULL::DATE AS limitation_ends, n.pos AS amount_at_risk,
       'NPA for ' || date_diff('day', n.npa_date, {{as_on_date}}) || ' days with no legal action' AS reason, 'Medium' AS severity, n.row_no AS source_row_no
FROM npa n WHERE n.lan IN (SELECT lan FROM live) AND n.lan NOT IN (SELECT lan FROM lt)
  AND date_diff('day', n.npa_date, {{as_on_date}}) > {{legal_action_days}}
UNION ALL
SELECT lan, 'lan', npa_date, limit_date::DATE, recovery_amount,
       CASE WHEN limit_date <= {{as_on_date}} THEN 'limitation period ended: recovery may be time-barred'
            ELSE 'limitation period ends within ' || {{warning_days}} || ' days: obtain an acknowledgement or file' END,
       CASE WHEN limit_date <= {{as_on_date}} THEN 'High' ELSE 'Medium' END, _row_no
FROM lim WHERE limit_date <= {{as_on_date}} + INTERVAL ({{warning_days}}) DAY
UNION ALL
SELECT 'Route ' || legal_status, 'segment', NULL, NULL, rec, n || ' cases, recoveries by legal route (working paper)', 'Low', NULL
FROM rt
