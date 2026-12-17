-- EC-05 SICR Test: Stage 1 loans showing a significant increase in credit risk:
-- restructured, over 30 DPD (rebuttable presumption, Ind AS 109.5.5.11), bureau score fallen
-- by bureau_score_drop or more since origination, delinquent with another lender (bureau
-- refresh), or another loan of the same borrower in Stage 2 or 3.
-- requires: ead
-- param bureau_score_drop = 50
-- param external_dpd_trigger = 30
WITH e AS (SELECT * FROM v_ead WHERE tape = {{as_on_date}}),
b AS (
  SELECT customer_id, arg_max(current_bureau_score, coalesce(as_on_date, _tape_date)) AS score_now,
         arg_max(external_dpd, coalesce(as_on_date, _tape_date)) AS ext_dpd
  FROM silver_bureau_refresh_file GROUP BY 1),
worse AS (SELECT DISTINCT customer_id FROM e WHERE stage IN ('STAGE2', 'STAGE3')),
x AS (
  SELECT e.lan, e.customer_id, e.dpd, e.outstanding_principal, e._row_no, m.bureau_score AS score0, b.score_now, b.ext_dpd,
         list_filter([
           CASE WHEN coalesce(e.restructure_flag, false) THEN 'restructured' END,
           CASE WHEN e.dpd > 30 THEN 'over 30 DPD' END,
           CASE WHEN m.bureau_score - b.score_now >= {{bureau_score_drop}} THEN 'bureau score fell ' || (m.bureau_score - b.score_now) || ' points' END,
           CASE WHEN b.ext_dpd > {{external_dpd_trigger}} THEN 'delinquent with another lender' END,
           CASE WHEN w.customer_id IS NOT NULL THEN 'another loan of the borrower in Stage 2/3' END], lambda x: x IS NOT NULL) AS triggers
  FROM e JOIN v_loan m USING (lan) LEFT JOIN b ON b.customer_id = e.customer_id
  LEFT JOIN worse w ON w.customer_id = e.customer_id
  WHERE e.stage = 'STAGE1')
SELECT lan AS entity_id, 'STAGE2' AS expected, 'STAGE1' AS actual, array_to_string(triggers, '; ') AS sicr_triggers,
       outstanding_principal AS amount_at_risk, _row_no AS source_row_no,
       'Stage 1 loan with a significant increase in credit risk' AS reason,
       CASE WHEN len(triggers) > 1 OR dpd > 30 THEN 'High' ELSE 'Medium' END AS severity
FROM x WHERE len(triggers) > 0
