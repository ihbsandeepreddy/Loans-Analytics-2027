-- CR-11 CIC Reporting: the bureau submission must agree with the EAD for each tape:
-- outstanding, DPD, asset class; closed loans must not be reported open.
-- requires: cic_submission_file, ead
-- param tolerance_abs = 1
WITH c AS (SELECT *, coalesce(as_on_date, _tape_date) AS tape FROM silver_cic_submission_file)
SELECT c.lan AS entity_id, c.tape AS as_on_date,
       c.reported_outstanding, e.outstanding_principal, c.reported_dpd, e.dpd,
       c.reported_asset_class, e.asset_class,
       coalesce(e.outstanding_principal, c.reported_outstanding) AS amount_at_risk,
       concat_ws('; ',
         CASE WHEN e.lan IS NULL AND cl.lan IS NOT NULL THEN 'closed loan reported as open' END,
         CASE WHEN e.lan IS NULL AND cl.lan IS NULL THEN 'reported but not in EAD' END,
         CASE WHEN abs(c.reported_outstanding - e.outstanding_principal) > {{tolerance_abs}} THEN 'outstanding differs' END,
         CASE WHEN c.reported_dpd IS DISTINCT FROM e.dpd AND e.lan IS NOT NULL THEN 'DPD differs' END,
         CASE WHEN c.reported_asset_class IS DISTINCT FROM e.asset_class AND e.lan IS NOT NULL THEN 'asset class differs' END)
         AS reason,
       CASE WHEN e.npa_flag AND c.reported_asset_class = 'STD' THEN 'High' END AS severity,
       c._row_no AS source_row_no
FROM c LEFT JOIN v_ead e ON e.lan = c.lan AND e.tape = c.tape
LEFT JOIN silver_closed_loan_list cl ON cl.lan = c.lan AND cl.closure_date <= c.tape
WHERE upper(coalesce(c.reported_status, 'ACTIVE')) = 'ACTIVE'
  AND (e.lan IS NULL OR abs(c.reported_outstanding - e.outstanding_principal) > {{tolerance_abs}}
       OR c.reported_dpd IS DISTINCT FROM e.dpd OR c.reported_asset_class IS DISTINCT FROM e.asset_class)
