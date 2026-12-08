-- AC-02 Tranche Totals: cumulative tranches above sanction, and tranches paid after the
-- sanction validity period (when the period is set).
-- requires: disbursement_report
-- param tolerance_abs = 1
WITH t AS (
  SELECT d.lan, sum(d.tranche_amount) AS tranches, max(d.sanction_amount) AS sanction_amount,
         count(*) AS n, max(d.tranche_date) AS last_tranche, min(l.sanction_date) AS sanction_date
  FROM silver_disbursement_report d LEFT JOIN v_loan l USING (lan) GROUP BY d.lan)
SELECT lan AS entity_id, sanction_amount AS expected, tranches AS actual,
       tranches - sanction_amount AS difference, n AS tranche_count, sanction_amount AS amount_at_risk,
       CASE WHEN tranches > sanction_amount + {{tolerance_abs}} THEN 'tranches exceed sanction'
            ELSE 'tranche after sanction validity' END AS reason
FROM t
WHERE tranches > sanction_amount + {{tolerance_abs}}
   OR ({{sanction_validity_days}} IS NOT NULL
       AND days(sanction_date, last_tranche) > {{sanction_validity_days}})
