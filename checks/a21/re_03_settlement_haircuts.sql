-- RE-03 Settlement Haircuts: haircut % = waiver / outstanding at closure. Settlements above
-- max_haircut_pct, and approvers whose average haircut is more than approver_gap_points above
-- the average of all settlements, are listed.
-- requires: closed_loan_list
-- param max_haircut_pct = 40
-- param approver_gap_points = 15
WITH s AS (
  SELECT c.lan, c.closure_date, c.approval_ref, c.waiver_amount, c.outstanding_at_closure, c.settlement_amount, c._row_no, m.branch_code,
         c.waiver_amount * 100 / nullif(c.outstanding_at_closure, 0) AS haircut
  FROM silver_closed_loan_list c LEFT JOIN v_loan m USING (lan) WHERE coalesce(c.waiver_amount, 0) > 0),
a AS (SELECT coalesce(approval_ref, 'no approval') AS approver, count(*) AS n, avg(haircut) AS h, sum(waiver_amount) AS w FROM s GROUP BY 1),
o AS (SELECT avg(haircut) AS h FROM s)
SELECT lan AS entity_id, 'lan' AS entity_type, branch_code, approval_ref, {{max_haircut_pct}} AS expected, round(haircut, 2) AS actual,
       waiver_amount AS amount_at_risk,
       CASE WHEN approval_ref IS NULL THEN 'settlement waiver with no approval reference' ELSE 'settlement haircut above the policy limit' END AS reason,
       'High' AS severity, _row_no AS source_row_no
FROM s WHERE haircut > {{max_haircut_pct}} OR approval_ref IS NULL
UNION ALL
SELECT approver, 'user', NULL, approver, round(o.h, 2), round(a.h, 2), w, 'approver''s settlements more generous than average', 'Medium', NULL
FROM a, o WHERE a.n >= 3 AND a.h > o.h + {{approver_gap_points}}
