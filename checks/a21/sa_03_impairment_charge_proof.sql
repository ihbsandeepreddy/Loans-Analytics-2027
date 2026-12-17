-- SA-03 Impairment Charge Proof: ECL movement from the first tape of the period to the latest,
-- split into new loans, loans derecognised (repaid or closed), loans written off, stage
-- transfers and remeasurement of loans that stayed in the same stage. P&L charge = closing
-- ECL - opening ECL + write-offs - recoveries of written-off loans. Components are listed
-- for agreement to the impairment note (Low); a split that does not add up is High.
-- requires: ead
WITH t AS (SELECT min(tape) AS t0, max(tape) AS t1 FROM v_ead),
a AS (SELECT lan, stage, provision_amount AS p FROM v_ead, t WHERE tape = t.t0),
b AS (SELECT lan, stage, provision_amount AS p FROM v_ead, t WHERE tape = t.t1),
w AS (
  SELECT lan, sum(write_off_amount) AS wo, sum(coalesce(recovery_amount, 0)) AS rec FROM silver_write_off_register, t
  WHERE write_off_date > t.t0 AND write_off_date <= t.t1 GROUP BY 1),
j AS (SELECT coalesce(a.lan, b.lan) AS lan, a.stage AS s0, b.stage AS s1, coalesce(a.p, 0) AS p0, coalesce(b.p, 0) AS p1
      FROM a FULL JOIN b USING (lan)),
c AS (
  SELECT '1. Opening ECL' AS item, sum(p0) AS v FROM j
  UNION ALL SELECT '2. New loans', sum(p1) FROM j WHERE s0 IS NULL
  UNION ALL SELECT '3. Written off (ECL released)', -sum(p0) FROM j WHERE s1 IS NULL AND lan IN (SELECT lan FROM w)
  UNION ALL SELECT '4. Repaid or closed (ECL released)', -sum(p0) FROM j WHERE s1 IS NULL AND lan NOT IN (SELECT lan FROM w)
  UNION ALL SELECT '5. Stage transfers', sum(p1 - p0) FROM j WHERE s0 IS NOT NULL AND s1 IS NOT NULL AND s0 <> s1
  UNION ALL SELECT '6. Remeasurement in the same stage', sum(p1 - p0) FROM j WHERE s0 = s1
  UNION ALL SELECT '7. Closing ECL', sum(p1) FROM j
  UNION ALL SELECT '8. Write-offs in the period', sum(wo) FROM w
  UNION ALL SELECT '9. Recoveries of written-off loans', -sum(rec) FROM w),
v AS (SELECT item, coalesce(v, 0) AS v FROM c),
chk AS (
  SELECT sum(v) FILTER (WHERE item < '7') AS rolled, sum(v) FILTER (WHERE item LIKE '7%') AS closing,
         sum(v) FILTER (WHERE item LIKE '7%') - sum(v) FILTER (WHERE item LIKE '1%')
           + sum(v) FILTER (WHERE item LIKE '8%') + sum(v) FILTER (WHERE item LIKE '9%') AS charge FROM v)
SELECT item AS entity_id, 'portfolio' AS entity_type, NULL AS expected, v AS actual, NULL AS difference,
       abs(v) AS amount_at_risk, 'impairment movement recomputed: agree to the impairment note' AS reason, 'Low' AS severity
FROM v
UNION ALL
SELECT '10. P&L impairment charge (recomputed)', 'portfolio', NULL, charge, NULL, abs(charge),
       'closing - opening ECL + write-offs - recoveries: agree to the impairment charge in P&L', 'Low' FROM chk
UNION ALL
SELECT 'ECL movement does not add up', 'portfolio', closing, rolled, rolled - closing, abs(rolled - closing),
       'opening + components differ from the closing ECL', 'High' FROM chk WHERE abs(rolled - closing) > 1
