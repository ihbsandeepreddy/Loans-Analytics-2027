-- RG-01 SMA Classification: borrower-level SMA (worst DPD across the borrower's loans) at
-- the latest tape, recomputed from the EAD and compared with the CRILC return (borrowers at or
-- above crilc_threshold_inr) and with the CIC submission (each loan's reported DPD and class).
-- RBI IRACP: SMA-0 1-30, SMA-1 31-60, SMA-2 61-90 days; NPA above 90.
-- requires: ead
-- param crilc_threshold_inr = 50000000
-- severity high = reason LIKE '%not reported%' OR reason LIKE '%understated%'
WITH b AS (
  SELECT customer_id, max(dpd) AS dpd, sum(outstanding_principal) AS exposure
  FROM v_ead WHERE tape = {{as_on_date}} AND customer_id IS NOT NULL GROUP BY 1),
s AS (
  SELECT *, CASE WHEN dpd <= 0 THEN 'STD' WHEN dpd <= 30 THEN 'SMA-0' WHEN dpd <= 60 THEN 'SMA-1'
                 WHEN dpd <= 90 THEN 'SMA-2' ELSE 'NPA' END AS sma FROM b),
crilc AS (
  SELECT customer_id, max(sma_status) AS sma_status FROM silver_crilc_return
  WHERE coalesce(as_on_date, _tape_date) = {{as_on_date}} GROUP BY 1),
cic AS (
  SELECT c.lan, c.reported_dpd, c.reported_asset_class, e.dpd, e.customer_id, e.outstanding_principal, c._row_no
  FROM silver_cic_submission_file c JOIN v_ead e ON e.lan = c.lan AND e.tape = coalesce(c.as_on_date, c._tape_date)
  WHERE e.tape = {{as_on_date}})
SELECT s.customer_id AS entity_id, 'customer' AS entity_type, s.sma AS expected,
       coalesce(c.sma_status, 'not reported') AS actual, s.dpd AS borrower_dpd, s.exposure AS amount_at_risk,
       CASE WHEN c.customer_id IS NULL THEN 'exposure at or above the CRILC threshold not reported to CRILC'
            ELSE 'SMA status in CRILC differs from the recomputed borrower-level status' END AS reason
FROM s LEFT JOIN crilc c USING (customer_id)
WHERE (c.customer_id IS NOT NULL AND c.sma_status <> s.sma AND NOT (s.sma = 'NPA' AND c.sma_status LIKE 'SMA-2%'))
   OR (c.customer_id IS NULL AND s.exposure >= {{crilc_threshold_inr}} AND s.sma <> 'STD')
UNION ALL
SELECT lan, 'lan', CAST(dpd AS VARCHAR), CAST(reported_dpd AS VARCHAR), dpd, outstanding_principal,
       CASE WHEN reported_dpd < dpd THEN 'DPD reported to the credit bureau understated against the EAD'
            ELSE 'DPD reported to the credit bureau overstated against the EAD' END
FROM cic WHERE reported_dpd IS DISTINCT FROM dpd
