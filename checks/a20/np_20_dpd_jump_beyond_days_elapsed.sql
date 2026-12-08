-- NP-20 DPD Jump Beyond Days Elapsed: DPD rose by more than the days between two tapes
-- (EAD and NPA Report).
-- requires: ead
WITH x AS (
  SELECT 'ead' AS src, lan, tape, dpd, _row_no FROM v_ead
  UNION ALL SELECT 'npa_report', lan, tape, dpd, _row_no FROM v_npa),
y AS (SELECT *, lag(dpd) OVER w AS prev_dpd, lag(tape) OVER w AS prev_tape
      FROM x WINDOW w AS (PARTITION BY src, lan ORDER BY tape))
SELECT lan AS entity_id, tape AS as_on_date, src AS source_report, days(prev_tape, tape) AS expected,
       dpd - prev_dpd AS actual, (dpd - prev_dpd) - days(prev_tape, tape) AS difference, prev_dpd, dpd,
       _row_no AS source_row_no
FROM y
WHERE prev_tape IS NOT NULL AND prev_tape IN (SELECT prev_tape FROM v_tapes WHERE tape = y.tape)
  AND dpd - prev_dpd > days(prev_tape, tape)
