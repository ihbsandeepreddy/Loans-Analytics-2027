-- CT-07 Subsequent Events: events dated after the period end that bear on period-end
-- classification: write-offs, upgrades, and large recoveries on loans NPA at the period end.
-- All are listed for review (Medium); none should change period-end numbers without an
-- adjusting-event assessment.
-- requires: npa_report
-- param large_recovery_inr = 100000
WITH npa AS (SELECT lan FROM v_ead WHERE tape = {{as_on_date}} AND npa_flag)
SELECT lan || '|write-off' AS entity_id, 'event' AS entity_type, lan, write_off_date AS event_date,
       write_off_amount AS amount_at_risk, 'write-off after the period end' AS reason
FROM silver_write_off_register WHERE write_off_date > {{period_end}}
UNION ALL
SELECT DISTINCT lan || '|upgrade', 'event', lan, upgrade_date, outstanding_principal, 'upgrade after the period end'
FROM silver_npa_report WHERE upgrade_date > {{period_end}}
UNION ALL
SELECT receipt_no, 'receipt', lan, receipt_date, receipt_amount, 'large recovery on a period-end NPA'
FROM silver_collection_report
WHERE receipt_date > {{period_end}} AND lan IN (SELECT lan FROM npa) AND receipt_amount >= {{large_recovery_inr}}
