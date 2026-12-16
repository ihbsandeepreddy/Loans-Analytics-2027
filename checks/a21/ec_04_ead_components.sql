-- EC-04 EAD Components: EAD should cover principal, accrued interest and, for partly
-- disbursed loans, the undisbursed sanction x credit conversion factor. Loans whose EAD is
-- below that by more than the tolerance are listed.
-- requires: ead
-- param ccf = 1
-- param tolerance_abs = 100
WITH u AS (
  SELECT m.lan, m.sanction_amount, coalesce(sum(d.tranche_amount), max(m.disbursed_amount)) AS disbursed
  FROM v_loan m LEFT JOIN silver_disbursement_report d USING (lan) GROUP BY ALL),
x AS (
  SELECT e.lan, e.outstanding_principal, coalesce(e.accrued_interest, 0) AS accrued, e.ead_amount, e._row_no,
         greatest(coalesce(u.sanction_amount, 0) - coalesce(u.disbursed, 0), 0) AS undrawn
  FROM v_ead e LEFT JOIN u USING (lan) WHERE e.tape = {{as_on_date}})
SELECT lan AS entity_id, round(outstanding_principal + accrued + undrawn * {{ccf}}, 2) AS expected,
       ead_amount AS actual, ead_amount - round(outstanding_principal + accrued + undrawn * {{ccf}}, 2) AS difference,
       undrawn AS undisbursed_amount, outstanding_principal AS amount_at_risk, _row_no AS source_row_no,
       CASE WHEN undrawn > 0 AND ead_amount < outstanding_principal + accrued + undrawn * {{ccf}} - {{tolerance_abs}}
            THEN 'undisbursed committed amount left out of EAD' ELSE 'EAD below principal plus accrued interest' END AS reason
FROM x
WHERE ead_amount < outstanding_principal + accrued + undrawn * {{ccf}} - {{tolerance_abs}}
