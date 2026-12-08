-- NP-17 Upgraded but still NPA: NPA flag set while the stage is not Stage 3, or the flag
-- removed while the stage stays Stage 3. Agree each to NP-03.
-- requires: ead
SELECT lan AS entity_id, tape AS as_on_date, stage, npa_flag, dpd, outstanding_principal AS amount_at_risk,
       CASE WHEN npa_flag THEN 'NPA flag set, stage ' || stage ELSE 'Stage 3 without NPA flag' END AS reason,
       _row_no AS source_row_no
FROM v_ead
WHERE (npa_flag AND stage <> 'STAGE3') OR (NOT npa_flag AND stage = 'STAGE3')
