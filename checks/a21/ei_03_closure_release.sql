-- EI-03 Closure Release: loans foreclosed, prepaid, closed or written off must have their
-- unamortised fees released to profit and loss in the closure month. Any EIR schedule row
-- dated after the closure month still carrying a balance, or still amortising, is listed.
-- requires: eir_schedule
-- param tolerance_abs = 1
WITH c AS (
  SELECT lan, min(closure_date) AS closed_on, 'closed' AS how FROM silver_closed_loan_list GROUP BY 1
  UNION ALL
  SELECT lan, min(write_off_date), 'written off' FROM silver_write_off_register GROUP BY 1),
x AS (
  SELECT s.lan, coalesce(s.as_on_date, s._tape_date) AS d, s.unamortised_fee_amount, s.eir_amortisation_amount,
         s._row_no, c.closed_on, c.how
  FROM silver_eir_schedule s JOIN c USING (lan)
  WHERE coalesce(s.as_on_date, s._tape_date) > last_day(c.closed_on))
SELECT lan AS entity_id, d AS as_on_date, closed_on, how AS closure, 0 AS expected,
       unamortised_fee_amount AS actual, unamortised_fee_amount AS difference,
       unamortised_fee_amount AS amount_at_risk, _row_no AS source_row_no,
       CASE WHEN unamortised_fee_amount > {{tolerance_abs}} THEN 'unamortised fee still carried after the loan was ' || how
            ELSE 'fee still amortising after the loan was ' || how END AS reason
FROM x WHERE unamortised_fee_amount > {{tolerance_abs}} OR eir_amortisation_amount > {{tolerance_abs}}
