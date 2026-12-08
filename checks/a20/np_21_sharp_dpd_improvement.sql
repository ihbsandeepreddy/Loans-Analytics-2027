-- NP-21 Sharp DPD Improvement: DPD fell by dpd_drop_days or more between consecutive
-- tapes with no receipt in between (a cure with no cash).
-- requires: ead, collection_report
WITH e AS (SELECT lan, tape, dpd, outstanding_principal, _row_no,
                  lag(dpd) OVER w AS prev_dpd, lag(tape) OVER w AS prev_tape
           FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape))
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.prev_dpd AS expected, e.dpd AS actual,
       e.dpd - e.prev_dpd AS difference, e.outstanding_principal AS amount_at_risk,
       'DPD fell with no receipt in the period' AS reason, e._row_no AS source_row_no
FROM e
WHERE e.prev_dpd - e.dpd >= {{dpd_drop_days}}
  AND NOT EXISTS (SELECT 1 FROM silver_collection_report c WHERE c.lan = e.lan
                  AND c.receipt_date > e.prev_tape AND c.receipt_date <= e.tape)
