-- EC-06 Cure and Probation: loans moved back from Stage 3 (or 2) to a better stage before
-- completing probation_months at that stage, and cured loans that re-defaulted within
-- redefault_window_months.
-- requires: ead
-- param probation_months = 3
-- param redefault_window_months = 12
WITH s AS (
  SELECT lan, tape, stage, dpd, outstanding_principal, _row_no,
         lag(stage) OVER (PARTITION BY lan ORDER BY tape) AS prev_stage
  FROM v_ead),
cure AS (SELECT * FROM s WHERE prev_stage > stage),
stay AS (
  SELECT c.lan, c.tape, c.prev_stage, c.stage, c.outstanding_principal, c._row_no,
         (SELECT count(*) FROM s x WHERE x.lan = c.lan AND x.tape < c.tape AND x.tape >= c.tape - INTERVAL ({{probation_months}}) MONTH
                AND x.dpd <= 30) AS clean_months,
         (SELECT min(x.tape) FROM s x WHERE x.lan = c.lan AND x.tape > c.tape AND x.stage >= c.prev_stage
                AND x.tape <= c.tape + INTERVAL ({{redefault_window_months}}) MONTH) AS redefault_tape
  FROM cure c)
SELECT lan AS entity_id, tape AS as_on_date, prev_stage || ' -> ' || stage AS movement, clean_months,
       redefault_tape, outstanding_principal AS amount_at_risk, _row_no AS source_row_no,
       CASE WHEN redefault_tape IS NOT NULL THEN 'cured loan fell back within the re-default window'
            ELSE 'stage upgraded before the probation period was completed' END AS reason,
       CASE WHEN redefault_tape IS NOT NULL THEN 'High' ELSE 'Medium' END AS severity
FROM stay WHERE redefault_tape IS NOT NULL OR clean_months < {{probation_months}}
