-- CR-07 NPA Report Tie-out: per LAN and tape, the NPA flag must agree between the EAD and
-- the NPA Report, every EAD loan with DPD above 0 must be in the NPA Report, and DPD above
-- 90 must carry the NPA flag in both.
-- requires: npa_report, ead
-- param npa_dpd_threshold = 90
WITH m AS (
  SELECT e.lan, e.tape, e.dpd, e.npa_flag, e.outstanding_principal, e._row_no,
         n.dpd AS npa_dpd, n.npa_flag AS npa_npa_flag, n.lan IS NOT NULL AS in_npa
  FROM v_ead e LEFT JOIN v_npa n ON n.lan = e.lan AND n.tape = e.tape)
SELECT lan AS entity_id, tape AS as_on_date, outstanding_principal AS amount_at_risk,
       dpd, npa_flag, npa_dpd, npa_npa_flag,
       concat_ws('; ',
         CASE WHEN in_npa AND npa_flag IS DISTINCT FROM npa_npa_flag THEN 'NPA flag differs' END,
         CASE WHEN NOT in_npa AND dpd > 0 THEN 'DPD > 0 but not in NPA Report' END,
         CASE WHEN dpd > {{npa_dpd_threshold}} AND NOT coalesce(npa_flag, FALSE) THEN 'EAD DPD > 90 not NPA' END,
         CASE WHEN npa_dpd > {{npa_dpd_threshold}} AND NOT coalesce(npa_npa_flag, FALSE) THEN 'NPA Report DPD > 90 not NPA' END)
         AS reason, _row_no AS source_row_no
FROM m
WHERE (in_npa AND npa_flag IS DISTINCT FROM npa_npa_flag) OR (NOT in_npa AND dpd > 0)
   OR (dpd > {{npa_dpd_threshold}} AND NOT coalesce(npa_flag, FALSE))
   OR (npa_dpd > {{npa_dpd_threshold}} AND NOT coalesce(npa_npa_flag, FALSE))
