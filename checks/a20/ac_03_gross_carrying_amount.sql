-- AC-03 Gross Carrying Amount: at the first EAD tape after disbursement, outstanding
-- principal + principal collected to that tape must equal the disbursed principal.
-- requires: ead, disbursement_report
-- param tolerance_abs = 1
WITH first_tape AS (
  SELECT e.* FROM v_ead e
  JOIN (SELECT lan, min(tape) AS tape FROM v_ead GROUP BY lan) f USING (lan, tape)),
d AS (SELECT lan, sum(disbursed_amount) FILTER (WHERE tranche_no = 1 OR tranche_no IS NULL) AS disbursed,
             min(disbursement_date) AS disbursement_date
      FROM silver_disbursement_report GROUP BY lan),
c AS (SELECT f.lan, coalesce(sum(r.principal_allocated), 0) AS principal_collected
      FROM first_tape f LEFT JOIN silver_collection_report r
        ON r.lan = f.lan AND r.receipt_date <= f.tape GROUP BY f.lan)
SELECT f.lan AS entity_id, f.tape AS as_on_date, d.disbursed AS expected,
       f.outstanding_principal + c.principal_collected AS actual,
       f.outstanding_principal + c.principal_collected - d.disbursed AS difference,
       d.disbursed AS amount_at_risk, f._row_no AS source_row_no
FROM first_tape f JOIN d USING (lan) JOIN c USING (lan)
WHERE d.disbursement_date >= {{period_start}} - INTERVAL 31 DAY
  AND d.disbursement_date <= f.tape
  AND abs(f.outstanding_principal + c.principal_collected - d.disbursed) > {{tolerance_abs}}
