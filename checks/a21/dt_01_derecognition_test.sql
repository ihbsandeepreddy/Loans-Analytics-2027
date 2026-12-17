-- DT-01 Derecognition Test (Ind AS 109.3.2): for each assigned or securitised pool, the
-- retained share (MRR), credit enhancement and first-loss support as % of the pool. Retained
-- exposure above retained_risk_pct, or any credit enhancement on a direct assignment, means
-- substantially all risks and rewards may not have passed: the pool should stay on book. The
-- loans of such a pool missing from the EAD (derecognised) are High. Pool agreements, when
-- loaded, are the evidence for recourse and servicing terms.
-- requires: assignment_register
-- param retained_risk_pct = 20
WITH a AS (
  SELECT pool_id, any_value(assignment_type) AS type, count(*) AS loans, sum(outstanding_principal) AS pos,
         max(retained_pct) AS retained_pct, sum(coalesce(credit_enhancement_amount, 0)) AS ce,
         count(*) FILTER (WHERE lan IN (SELECT lan FROM v_ead WHERE tape = {{as_on_date}})) AS on_book
  FROM silver_assignment_register GROUP BY 1),
x AS (SELECT *, coalesce(retained_pct, 0) + ce * 100 / nullif(pos, 0) AS retained_risk FROM a)
SELECT pool_id AS entity_id, 'pool' AS entity_type, type, loans, on_book AS loans_on_book, round(retained_risk, 2) AS actual,
       {{retained_risk_pct}} AS expected, pos AS amount_at_risk,
       CASE WHEN upper(type) = 'DA' AND ce > 0 THEN 'credit enhancement on a direct assignment (not allowed under the TDC Directions)'
            WHEN retained_risk > {{retained_risk_pct}} AND on_book < loans THEN 'significant risk retained but loans derecognised'
            WHEN retained_risk > {{retained_risk_pct}} THEN 'significant risk retained: pool kept on book'
            ELSE 'risks and rewards transferred: derecognition supported (agree to pool agreement)' END AS reason,
       CASE WHEN (upper(type) = 'DA' AND ce > 0) OR (retained_risk > {{retained_risk_pct}} AND on_book < loans) THEN 'High' ELSE 'Low' END AS severity
FROM x
