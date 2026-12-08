-- II-14 Bounce Charges: charges collected on a receipt above the bounces it clears x the
-- bounce charge rate (plus any foreclosure and penal charge).
-- requires: collection_report
-- param bounce_charge_rate = 500
-- param tolerance_abs = 1
WITH c AS (
  SELECT *, coalesce(bounce_count, 0) * coalesce(bounce_charge_rate, {{bounce_charge_rate}})
            + coalesce(foreclosure_charge_amount, 0) + coalesce(penal_charge_amount, 0) AS charges_due
  FROM silver_collection_report)
SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, receipt_date, bounce_count,
       charges_due AS expected, charges_allocated AS actual, charges_allocated - charges_due AS difference,
       charges_allocated AS amount_at_risk, _row_no AS source_row_no
FROM c WHERE charges_allocated > charges_due + {{tolerance_abs}}
