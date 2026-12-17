-- EC-10 Write-off vs Provision: loans written off whose provision at the tape before the
-- write-off covered less than min_cover_pct of the amount written off (under-provisioning).
-- requires: write_off_register, ead
-- param min_cover_pct = 50
WITH w AS (SELECT lan, write_off_date, write_off_amount, _row_no FROM silver_write_off_register),
p AS (
  SELECT w.lan, w.write_off_date, w.write_off_amount, w._row_no,
         (SELECT arg_max(e.provision_amount, e.tape) FROM v_ead e WHERE e.lan = w.lan AND e.tape < w.write_off_date) AS prov,
         (SELECT max(e.tape) FROM v_ead e WHERE e.lan = w.lan AND e.tape < w.write_off_date) AS prov_tape
  FROM w)
SELECT lan AS entity_id, write_off_date AS as_on_date, write_off_amount AS amount_at_risk,
       round(write_off_amount * {{min_cover_pct}} / 100, 2) AS expected, coalesce(prov, 0) AS actual,
       coalesce(prov, 0) - write_off_amount AS difference, prov_tape,
       round(coalesce(prov, 0) * 100 / nullif(write_off_amount, 0), 1) AS cover_pct,
       CASE WHEN prov IS NULL THEN 'written off with no provision on any earlier tape'
            ELSE 'provision held before write-off far below the amount written off' END AS reason,
       CASE WHEN coalesce(prov, 0) < write_off_amount * 0.2 THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM p WHERE coalesce(prov, 0) < write_off_amount * {{min_cover_pct}} / 100
