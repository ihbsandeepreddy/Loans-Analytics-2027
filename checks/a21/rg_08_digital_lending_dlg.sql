-- RG-08 Digital Lending DLG: default loss guarantee cover compared with the 5% cap on the
-- portfolio it covers (RBI DLG guidelines, 2023), and loans under DLG whose asset class
-- ignores their own DPD (a loan over 90 DPD not tagged NPA because the guarantee exists).
-- requires: dlg_register, ead
-- param dlg_cap_pct = 5
WITH d AS (
  SELECT lan, sum(dlg_amount) AS dlg FROM silver_dlg_register
  WHERE coalesce(as_on_date, _tape_date) <= {{as_on_date}} GROUP BY 1),
e AS (SELECT lan, dpd, npa_flag, outstanding_principal, _row_no FROM v_ead WHERE tape = {{as_on_date}}),
p AS (SELECT sum(d.dlg) AS dlg, sum(e.outstanding_principal) AS pos FROM d JOIN e USING (lan))
SELECT 'DLG|' || strftime({{as_on_date}}, '%Y-%m-%d') AS entity_id, 'portfolio' AS entity_type, round(pos * {{dlg_cap_pct}} / 100, 2) AS expected,
       dlg AS actual, dlg - round(pos * {{dlg_cap_pct}} / 100, 2) AS difference, dlg AS amount_at_risk,
       'default loss guarantee above the cap on the portfolio covered' AS reason, 'High' AS severity,
       NULL AS source_row_no
FROM p WHERE dlg > pos * {{dlg_cap_pct}} / 100
UNION ALL
SELECT e.lan, 'lan', 'NPA', 'standard', NULL, e.outstanding_principal,
       'loan under DLG over 90 DPD but not classified NPA', 'High', e._row_no
FROM e JOIN d USING (lan) WHERE e.dpd > 90 AND NOT coalesce(e.npa_flag, false)
