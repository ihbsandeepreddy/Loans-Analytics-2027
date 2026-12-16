-- FN-08 Application Velocity: applications sharing a mobile, device, e-mail or address with
-- burst_threshold or more applications in any rolling window_days days, and sourcing dealers
-- whose applications in a rolling window exceed dealer_burst_multiple x their usual weekly
-- volume. Every application in a burst is listed.
-- requires: application_data
-- param burst_threshold = 3
-- param window_days = 7
-- param dealer_burst_multiple = 4
WITH a AS (SELECT application_id, application_date::DATE AS d, mobile_no, device_id, email, address, dealer_code, _row_no FROM silver_application_data),
k AS (
  SELECT application_id, d, 'device' AS via, CAST(device_id AS VARCHAR) AS v, _row_no FROM a WHERE device_id IS NOT NULL
  UNION ALL SELECT application_id, d, 'mobile', CAST(mobile_no AS VARCHAR), _row_no FROM a WHERE mobile_no IS NOT NULL
  UNION ALL SELECT application_id, d, 'email', CAST(email AS VARCHAR), _row_no FROM a WHERE email IS NOT NULL
  UNION ALL SELECT application_id, d, 'address', CAST(address AS VARCHAR), _row_no FROM a WHERE address IS NOT NULL),
w AS (
  SELECT k.*, (SELECT count(*) FROM k k2 WHERE k2.via = k.via AND k2.v = k.v
                 AND abs(date_diff('day', k2.d, k.d)) < {{window_days}}) AS n
  FROM k),
dl AS (
  SELECT dealer_code, date_trunc('week', d) AS wk, count(*) AS n FROM a WHERE coalesce(dealer_code, 'DIRECT') <> 'DIRECT' GROUP BY ALL),
db AS (SELECT *, median(n) OVER (PARTITION BY dealer_code) AS usual FROM dl)
SELECT application_id AS entity_id, 'application' AS entity_type, string_agg(DISTINCT via, ', ') AS shared_via, max(n) AS applications_in_window,
       'burst of applications sharing an identifier' AS reason, 'High' AS severity, any_value(_row_no) AS source_row_no
FROM w WHERE n >= {{burst_threshold}} GROUP BY 1
UNION ALL
SELECT dealer_code || '|' || strftime(wk, '%Y-%m-%d'), 'dealer', 'dealer', n,
       'dealer sourced ' || n || ' applications in a week against a usual ' || usual, 'Medium', NULL
FROM db WHERE n >= greatest({{dealer_burst_multiple}} * usual, 10)
