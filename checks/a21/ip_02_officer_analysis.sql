-- IP-02 Sanctioning Officer Analysis: loans sanctioned above the approval level's limit in
-- the authority matrix are High. Per officer: volume, average ticket, deviations approved,
-- early defaults (over 30 DPD within six months on book), approvals within 5% below the
-- level limit, and approvals on holidays or outside business hours; officers more than
-- z_threshold standard deviations above their peers on any measure are listed.
-- requires: loan_master, authority_matrix
-- param z_threshold = 2
-- param business_hours = [9, 19]
WITH am AS (SELECT approval_level, max(max_sanction_amount) AS lim FROM silver_authority_matrix GROUP BY 1),
ev AS (SELECT lan, max(coalesce(approval_timestamp, event_timestamp)) FILTER (WHERE event_name = 'CREDIT_APPROVED') AS at FROM silver_event_log GROUP BY 1),
hol AS (SELECT DISTINCT holiday_date FROM silver_holiday_calendar),
ed AS (SELECT DISTINCT lan FROM v_ead WHERE mob <= 6 AND dpd > 30),
m AS (
  SELECT l.lan, l.sanction_approver_id AS officer, l.approval_level, l.sanction_amount, l._row_no, a.lim,
         coalesce(l.deviation_flag, false) AS dev, l.lan IN (SELECT lan FROM ed) AS early_default,
         l.sanction_amount BETWEEN a.lim * 0.95 AND a.lim AS near_limit,
         ev.at IS NOT NULL AND (hour(ev.at) < {{business_hours}}[1] OR hour(ev.at) >= {{business_hours}}[2]
           OR dayofweek(ev.at) = 0 OR ev.at::DATE IN (SELECT holiday_date FROM hol)) AS odd_hours
  FROM v_loan l LEFT JOIN am a USING (approval_level) LEFT JOIN ev USING (lan)
  WHERE l.sanction_approver_id IS NOT NULL),
o AS (
  SELECT officer, count(*) AS n, avg(sanction_amount) AS avg_ticket, sum(sanction_amount) AS amt,
         avg(dev::INT) * 100 AS dev_pct, avg(early_default::INT) * 100 AS early_pct,
         avg(near_limit::INT) * 100 AS near_pct, avg(odd_hours::INT) * 100 AS odd_pct
  FROM m GROUP BY 1),
z AS (
  SELECT *, list_filter([
      CASE WHEN (dev_pct - avg(dev_pct) OVER ()) / nullif(stddev_samp(dev_pct) OVER (), 0) > {{z_threshold}} THEN 'deviations ' || round(dev_pct, 1) || '%' END,
      CASE WHEN (early_pct - avg(early_pct) OVER ()) / nullif(stddev_samp(early_pct) OVER (), 0) > {{z_threshold}} THEN 'early defaults ' || round(early_pct, 1) || '%' END,
      CASE WHEN (near_pct - avg(near_pct) OVER ()) / nullif(stddev_samp(near_pct) OVER (), 0) > {{z_threshold}} THEN 'just below limit ' || round(near_pct, 1) || '%' END,
      CASE WHEN (odd_pct - avg(odd_pct) OVER ()) / nullif(stddev_samp(odd_pct) OVER (), 0) > {{z_threshold}} THEN 'out-of-hours ' || round(odd_pct, 1) || '%' END,
      CASE WHEN (avg_ticket - avg(avg_ticket) OVER ()) / nullif(stddev_samp(avg_ticket) OVER (), 0) > {{z_threshold}} THEN 'high average ticket' END],
      lambda v: v IS NOT NULL) AS flags
  FROM o)
SELECT lan AS entity_id, 'lan' AS entity_type, officer, lim AS expected, sanction_amount AS actual, sanction_amount - lim AS difference,
       sanction_amount AS amount_at_risk, 'sanctioned above the authority limit of level ' || approval_level AS reason,
       'High' AS severity, _row_no AS source_row_no
FROM m WHERE sanction_amount > lim
UNION ALL
SELECT officer, 'user', officer, NULL, n, NULL, amt, 'officer an outlier against peers: ' || array_to_string(flags, '; '), 'Medium', NULL
FROM z WHERE len(flags) > 0 AND n >= 5
