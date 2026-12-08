-- RR-13 EAD Rose While Future POS Fell: between consecutive tapes, the change in EAD must
-- equal the change in principal plus the change in accrued interest; flag LANs where EAD
-- and POS moved apart beyond that.
-- requires: ead
-- param tolerance_abs = 1
WITH e AS (
  SELECT lan, tape, ead_amount, outstanding_principal, accrued_interest, _row_no,
         ead_amount - lag(ead_amount) OVER w AS d_ead,
         outstanding_principal - lag(outstanding_principal) OVER w AS d_pos,
         accrued_interest - lag(accrued_interest) OVER w AS d_acc
  FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape))
SELECT lan AS entity_id, tape AS as_on_date, d_pos + d_acc AS expected, d_ead AS actual,
       d_ead - (d_pos + d_acc) AS difference, ead_amount AS amount_at_risk,
       CASE WHEN d_ead > 0 AND d_pos < 0 THEN 'EAD rose while POS fell'
            WHEN d_ead < 0 AND d_pos > 0 THEN 'EAD fell while POS rose'
            ELSE 'EAD movement not explained by principal and interest' END AS reason,
       _row_no AS source_row_no
FROM e WHERE d_ead IS NOT NULL AND abs(d_ead - (d_pos + d_acc)) > {{tolerance_abs}}
