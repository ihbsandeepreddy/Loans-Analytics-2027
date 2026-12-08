-- NP-02 Stage Mapping: NPA -> Stage 3; else DPD in the stage_2 band -> Stage 2; else
-- Stage 1. DPD above 90 without the NPA flag is High (IRACP).
-- requires: ead
WITH e AS (
  SELECT *, CASE WHEN npa_flag OR dpd >= {{stage_bands_dpd}}['stage_3'][1] THEN 'STAGE3'
                 WHEN dpd >= {{stage_bands_dpd}}['stage_2'][1] THEN 'STAGE2' ELSE 'STAGE1' END AS stage_expected
  FROM v_ead)
SELECT lan AS entity_id, tape AS as_on_date, stage_expected AS expected, stage AS actual, dpd, npa_flag,
       outstanding_principal AS amount_at_risk,
       CASE WHEN dpd >= {{stage_bands_dpd}}['stage_3'][1] AND NOT coalesce(npa_flag, FALSE) THEN 'DPD above 90 not tagged NPA'
            ELSE 'stage does not match DPD / NPA' END AS reason,
       CASE WHEN dpd >= {{stage_bands_dpd}}['stage_3'][1] AND NOT coalesce(npa_flag, FALSE) THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM e
WHERE stage IS DISTINCT FROM stage_expected
   OR (dpd >= {{stage_bands_dpd}}['stage_3'][1] AND NOT coalesce(npa_flag, FALSE))
