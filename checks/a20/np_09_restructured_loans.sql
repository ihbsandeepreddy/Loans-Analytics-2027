-- NP-09 Restructured Loans: restructured / moratorium loans with their original and
-- current terms and stage at the latest tape. A restructured loan still in Stage 1 (no
-- SICR) is High; the rest are listed for review.
-- requires: loan_master
SELECT l.lan AS entity_id, l.restructure_date, l.original_tenure_months, l.tenure_months,
       l.original_roi_pct, l.roi_pct, l.original_emi_amount AS expected, l.emi_amount AS actual,
       e.stage, e.dpd, l.original_emi_amount AS amount_at_risk,
       CASE WHEN coalesce(e.stage, 'STAGE1') = 'STAGE1' THEN 'restructured, still Stage 1'
            ELSE 'restructured loan' END AS reason,
       CASE WHEN coalesce(e.stage, 'STAGE1') = 'STAGE1' THEN 'High' ELSE 'Low' END AS severity
FROM v_loan l LEFT JOIN v_ead e ON e.lan = l.lan AND e.tape = {{as_on_date}}
WHERE l.restructure_flag OR l.restructure_date IS NOT NULL
