-- NP-13 Overdue Ageing: overdue amount = overdue principal + overdue interest; the EAD and
-- the NPA Report must agree on overdue amounts per LAN and tape; DPD above 0 needs an
-- overdue amount. The ageing table by bucket is in the dashboard.
-- requires: ead, npa_report
-- param tolerance_abs = 1
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.overdue_amount AS expected, n.overdue_amount AS actual,
       coalesce(n.overdue_amount, 0) - coalesce(e.overdue_amount, 0) AS difference, e.dpd,
       e.overdue_principal AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN abs(coalesce(e.overdue_amount, 0) - coalesce(e.overdue_principal, 0) - coalesce(e.overdue_interest, 0)) > {{tolerance_abs}}
              THEN 'EAD overdue amount is not principal + interest' END,
         CASE WHEN n.lan IS NOT NULL AND abs(coalesce(n.overdue_amount, 0) - coalesce(e.overdue_amount, 0)) > {{tolerance_abs}}
              THEN 'NPA Report overdue differs from EAD' END,
         CASE WHEN e.dpd > 0 AND coalesce(e.overdue_amount, 0) <= 0 THEN 'DPD with nothing overdue' END,
         CASE WHEN e.dpd = 0 AND coalesce(e.overdue_amount, 0) > {{tolerance_abs}} THEN 'overdue with DPD 0' END) AS reason,
       e._row_no AS source_row_no
FROM v_ead e LEFT JOIN v_npa n ON n.lan = e.lan AND n.tape = e.tape
WHERE abs(coalesce(e.overdue_amount, 0) - coalesce(e.overdue_principal, 0) - coalesce(e.overdue_interest, 0)) > {{tolerance_abs}}
   OR (n.lan IS NOT NULL AND abs(coalesce(n.overdue_amount, 0) - coalesce(e.overdue_amount, 0)) > {{tolerance_abs}})
   OR (e.dpd > 0 AND coalesce(e.overdue_amount, 0) <= 0)
   OR (e.dpd = 0 AND coalesce(e.overdue_amount, 0) > {{tolerance_abs}})
