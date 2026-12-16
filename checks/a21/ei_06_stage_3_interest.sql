-- EI-06 Stage 3 Interest (Ind AS 109.5.4.1(b)): interest on credit-impaired loans is EIR x
-- amortised cost (gross carrying amount - ECL). Each Stage 3 loan's income for the month is
-- recomputed for the accrual days and compared with the income booked in the Interest File.
-- requires: ead, interest_file, eir_schedule
-- param tolerance_abs = 100
WITH e AS (
  SELECT lan, tape, outstanding_principal, coalesce(accrued_interest, 0) AS accrued, coalesce(provision_amount, 0) AS ecl
  FROM v_ead WHERE stage = 'STAGE3'),
i AS (SELECT lan, tape, interest_income, accrual_days, _row_no FROM v_int),
r AS (SELECT lan, coalesce(as_on_date, _tape_date) AS tape, eir_pct FROM silver_eir_schedule),
x AS (
  SELECT e.lan, e.tape, i.interest_income, i._row_no, e.outstanding_principal,
         (e.outstanding_principal + e.accrued - e.ecl) * coalesce(r.eir_pct, m.roi_pct) / 100
           * coalesce(i.accrual_days, day(e.tape)) / 365 AS expected
  FROM e JOIN i USING (lan, tape) JOIN v_loan m ON m.lan = e.lan LEFT JOIN r ON r.lan = e.lan AND r.tape = e.tape)
SELECT lan AS entity_id, tape AS as_on_date, round(expected, 2) AS expected, interest_income AS actual,
       interest_income - round(expected, 2) AS difference, abs(interest_income - expected) AS amount_at_risk,
       CASE WHEN interest_income > expected THEN 'Stage 3 interest booked above EIR on net carrying amount'
            ELSE 'Stage 3 interest booked below EIR on net carrying amount' END AS reason,
       CASE WHEN interest_income > expected THEN 'High' ELSE 'Low' END AS severity, _row_no AS source_row_no
FROM x WHERE abs(interest_income - expected) > {{tolerance_abs}}
