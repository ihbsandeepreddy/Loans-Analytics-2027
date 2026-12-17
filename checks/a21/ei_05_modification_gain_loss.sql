-- EI-05 Modification Gain/Loss (Ind AS 109.5.4.3): for restructured loans, PV of the revised
-- EMIs (instalments due after the restructure date) at the original EIR, less the gross
-- carrying amount before modification (principal on the tape before the restructure). A
-- change in PV of substantial_modification_pct or more is a substantial modification that
-- needs a derecognition assessment; any smaller non-zero gain or loss must be booked.
-- requires: loan_master, repayment_schedule, eir_schedule
-- param substantial_modification_pct = 10
-- param tolerance_abs = 1000
WITH m AS (
  SELECT lan, restructure_date, emi_amount, original_emi_amount, _row_no FROM v_loan
  WHERE restructure_date IS NOT NULL OR coalesce(restructure_flag, false)),
r AS (SELECT lan, arg_min(eir_pct, coalesce(as_on_date, _tape_date)) AS eir FROM silver_eir_schedule GROUP BY 1),
g AS (
  SELECT m.lan, (SELECT arg_max(e.outstanding_principal, e.tape) FROM v_ead e
                 WHERE e.lan = m.lan AND e.tape < coalesce(m.restructure_date, DATE '2999-12-31')) AS gca
  FROM m),
f AS (
  SELECT m.lan, sum(s.emi_amount / power(1 + coalesce(r.eir, 12) / 1200, mdiff(coalesce(m.restructure_date, {{as_on_date}}), s.due_date))) AS pv
  FROM m JOIN silver_repayment_schedule s ON s.lan = m.lan AND s.due_date > coalesce(m.restructure_date, {{as_on_date}})
  LEFT JOIN r ON r.lan = m.lan GROUP BY 1)
SELECT m.lan AS entity_id, m.restructure_date, round(f.pv, 2) AS expected, g.gca AS actual,
       round(f.pv - g.gca, 2) AS difference, g.gca AS amount_at_risk, r.eir AS original_eir_pct,
       round((f.pv - g.gca) * 100 / nullif(g.gca, 0), 2) AS change_pct,
       CASE WHEN abs(f.pv - g.gca) >= g.gca * {{substantial_modification_pct}} / 100
            THEN 'substantial modification: assess derecognition of the original loan'
            ELSE 'modification gain or loss to agree to the amount booked' END AS reason,
       CASE WHEN abs(f.pv - g.gca) >= g.gca * {{substantial_modification_pct}} / 100 THEN 'High' ELSE 'Medium' END AS severity,
       m._row_no AS source_row_no
FROM m JOIN f USING (lan) JOIN g USING (lan) LEFT JOIN r USING (lan)
WHERE g.gca IS NOT NULL AND abs(f.pv - g.gca) > {{tolerance_abs}}
