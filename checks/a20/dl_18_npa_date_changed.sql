-- DL-18 NPA Date Changed: the NPA date of a loan must not change between tapes while it
-- stays NPA (no upgrade in between).
-- requires: npa_report
WITH n AS (
  SELECT lan, tape, npa_date, upgrade_date, lag(npa_date) OVER w AS prev_npa_date,
         lag(tape) OVER w AS prev_tape, lag(npa_flag) OVER w AS prev_flag, _row_no,
         outstanding_principal
  FROM v_npa WHERE npa_flag WINDOW w AS (PARTITION BY lan ORDER BY tape))
SELECT lan AS entity_id, tape AS as_on_date, prev_npa_date AS expected, npa_date AS actual,
       days(prev_npa_date, npa_date) AS days_moved, outstanding_principal AS amount_at_risk,
       _row_no AS source_row_no
FROM n
WHERE prev_npa_date IS NOT NULL AND npa_date IS DISTINCT FROM prev_npa_date
  AND NOT EXISTS (SELECT 1 FROM v_npa u WHERE u.lan = n.lan AND u.tape > n.prev_tape
                  AND u.tape <= n.tape AND (u.upgrade_date IS NOT NULL OR NOT u.npa_flag))
