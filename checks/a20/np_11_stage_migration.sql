-- NP-11 Stage Migration: per LAN, stage at the previous tape vs the current tape. Direct
-- jumps from Stage 1 to Stage 3 are High; Stage 3 to Stage 1 (upgrades, agree to NP-03)
-- are listed Low. The full matrix is in the dashboard.
-- requires: ead
WITH e AS (SELECT lan, tape, stage, outstanding_principal, _row_no,
                  lag(stage) OVER (PARTITION BY lan ORDER BY tape) AS prev_stage FROM v_ead)
SELECT lan AS entity_id, tape AS as_on_date, prev_stage AS expected, stage AS actual,
       outstanding_principal AS amount_at_risk, prev_stage || ' -> ' || stage AS reason,
       CASE WHEN prev_stage = 'STAGE1' THEN 'High' ELSE 'Low' END AS severity, _row_no AS source_row_no
FROM e
WHERE (prev_stage = 'STAGE1' AND stage = 'STAGE3') OR (prev_stage = 'STAGE3' AND stage = 'STAGE1')
