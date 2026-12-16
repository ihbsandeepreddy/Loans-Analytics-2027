-- DS-01 Credit Risk Tables (Ind AS 107.35H): gross carrying amount and ECL by stage at the
-- previous and latest tape, with the movement (new loans, transfers in and out, derecognised,
-- repayments). Each stage's table is listed for agreement to the note (Low); the EAD totals
-- that do not agree to the trial balance (loans 110100, impairment 119100) are High.
-- requires: ead
-- param tolerance_abs = 1000
WITH a AS (SELECT lan, stage, outstanding_principal AS gca, provision_amount AS ecl FROM v_ead WHERE tape = {{prev_tape}}),
b AS (SELECT lan, stage, outstanding_principal AS gca, provision_amount AS ecl FROM v_ead WHERE tape = {{as_on_date}}),
j AS (SELECT coalesce(b.lan, a.lan) AS lan, a.stage AS s0, b.stage AS s1, a.gca AS g0, b.gca AS g1, a.ecl AS e0, b.ecl AS e1
      FROM a FULL JOIN b USING (lan)),
st AS (SELECT DISTINCT stage FROM (SELECT stage FROM a UNION SELECT stage FROM b)),
mv AS (
  SELECT st.stage,
         sum(g0) FILTER (WHERE s0 = st.stage) AS opening,
         sum(g1) FILTER (WHERE s0 IS NULL AND s1 = st.stage) AS new_loans,
         sum(g0) FILTER (WHERE s0 <> st.stage AND s1 = st.stage) AS transfers_in,
         -sum(g0) FILTER (WHERE s0 = st.stage AND s1 <> st.stage) AS transfers_out,
         -sum(g0) FILTER (WHERE s0 = st.stage AND s1 IS NULL) AS derecognised,
         sum(g1 - g0) FILTER (WHERE s0 IS NOT NULL AND s1 = st.stage) AS repayments_net,
         sum(g1) FILTER (WHERE s1 = st.stage) AS closing,
         sum(e0) FILTER (WHERE s0 = st.stage) AS ecl_opening, sum(e1) FILTER (WHERE s1 = st.stage) AS ecl_closing
  FROM st, j GROUP BY 1),
tb AS (
  SELECT sum(gl_balance) FILTER (WHERE gl_code = '110100') AS loans, -sum(gl_balance) FILTER (WHERE gl_code = '119100') AS ecl
  FROM silver_gl_tb WHERE coalesce(as_on_date, _tape_date) = {{as_on_date}}),
tot AS (SELECT sum(gca) AS gca, sum(ecl) AS ecl FROM b)
SELECT stage AS entity_id, 'portfolio' AS entity_type, opening, coalesce(new_loans, 0) AS new_loans,
       coalesce(transfers_in, 0) AS transfers_in, coalesce(transfers_out, 0) AS transfers_out,
       coalesce(derecognised, 0) AS derecognised, coalesce(repayments_net, 0) AS repayments_net,
       closing AS actual, ecl_opening, ecl_closing, closing AS amount_at_risk,
       'Ind AS 107 stage movement recomputed: agree to the credit risk note' AS reason, 'Low' AS severity
FROM mv
UNION ALL
SELECT 'Loans vs trial balance', 'portfolio', NULL, NULL, NULL, NULL, NULL, NULL, tot.gca, NULL, NULL,
       abs(tot.gca - abs(tb.loans)), 'EAD principal does not agree to the trial balance (110100)', 'High'
FROM tot, tb WHERE tb.loans IS NOT NULL AND abs(tot.gca - abs(tb.loans)) > {{tolerance_abs}}
UNION ALL
SELECT 'ECL vs trial balance', 'portfolio', NULL, NULL, NULL, NULL, NULL, NULL, tot.ecl, NULL, NULL,
       abs(tot.ecl - abs(tb.ecl)), 'EAD provisions do not agree to the impairment allowance in the trial balance (119100)', 'High'
FROM tot, tb WHERE tb.ecl IS NOT NULL AND abs(tot.ecl - abs(tb.ecl)) > {{tolerance_abs}}
