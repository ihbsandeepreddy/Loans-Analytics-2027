-- DS-02 Maturity Analysis: principal falling due within 12 months of the reporting date
-- (current) and after (non-current) from the repayment schedules of live loans; the split is
-- listed for the Schedule III / Ind AS 107 note (Low). Loans whose principal scheduled after
-- the reporting date differs from the principal not yet due (outstanding less overdue) are
-- listed: their maturity pattern would not agree to the balance sheet.
-- requires: repayment_schedule, ead
-- param tolerance_abs = 1000
WITH e AS (SELECT lan, outstanding_principal - coalesce(overdue_principal, 0) AS not_due, npa_flag, _row_no
           FROM v_ead WHERE tape = {{as_on_date}}),
r AS (
  SELECT lan, sum(principal_due) FILTER (WHERE due_date <= {{as_on_date}} + INTERVAL 12 MONTH) AS current,
         sum(principal_due) FILTER (WHERE due_date > {{as_on_date}} + INTERVAL 12 MONTH) AS non_current,
         sum(principal_due) AS future
  FROM silver_repayment_schedule WHERE due_date > {{as_on_date}} GROUP BY 1)
SELECT 'Within 12 months' AS entity_id, 'portfolio' AS entity_type, NULL AS expected, sum(r.current) AS actual,
       NULL AS difference, sum(r.current) AS amount_at_risk, 'current portion recomputed: agree to the maturity note' AS reason,
       'Low' AS severity, NULL AS source_row_no
FROM e JOIN r USING (lan)
UNION ALL
SELECT 'After 12 months', 'portfolio', NULL, sum(r.non_current), NULL, sum(r.non_current),
       'non-current portion recomputed: agree to the maturity note', 'Low', NULL
FROM e JOIN r USING (lan)
UNION ALL
SELECT e.lan, 'lan', e.not_due, coalesce(r.future, 0), coalesce(r.future, 0) - e.not_due,
       abs(coalesce(r.future, 0) - e.not_due),
       'principal scheduled after the reporting date differs from the principal not yet due', 'Medium', e._row_no
FROM e LEFT JOIN r USING (lan)
WHERE NOT coalesce(e.npa_flag, false) AND abs(coalesce(r.future, 0) - e.not_due) > {{tolerance_abs}}
