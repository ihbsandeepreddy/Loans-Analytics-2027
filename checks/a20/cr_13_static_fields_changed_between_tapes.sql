-- CR-13 Static Fields Changed Between Tapes: customer, product, disbursed amount,
-- disbursement date, and ROI on fixed-rate loans must not change from one tape to the next
-- unless the change log records the change.
-- requires: ead
WITH e AS (
  SELECT e.*, lag(tape) OVER w AS prev_tape, lag(customer_id) OVER w AS p_customer,
         lag(product_code) OVER w AS p_product, lag(disbursed_amount) OVER w AS p_disbursed,
         lag(disbursement_date) OVER w AS p_disb_date, lag(roi_pct) OVER w AS p_roi
  FROM v_ead e WINDOW w AS (PARTITION BY lan ORDER BY tape)),
c AS (
  SELECT e.lan, e.tape, e.prev_tape, e._row_no, e.disbursed_amount,
         concat_ws(', ',
           CASE WHEN e.customer_id IS DISTINCT FROM p_customer THEN 'customer_id' END,
           CASE WHEN e.product_code IS DISTINCT FROM p_product THEN 'product_code' END,
           CASE WHEN e.disbursed_amount IS DISTINCT FROM p_disbursed THEN 'disbursed_amount' END,
           CASE WHEN e.disbursement_date IS DISTINCT FROM p_disb_date THEN 'disbursement_date' END,
           CASE WHEN l.rate_type = 'FIXED' AND e.roi_pct IS DISTINCT FROM p_roi THEN 'roi_pct' END)
           AS fields
  FROM e LEFT JOIN v_loan l USING (lan) WHERE e.prev_tape IS NOT NULL)
SELECT lan AS entity_id, tape AS as_on_date, prev_tape, fields AS fields_changed,
       disbursed_amount AS amount_at_risk, _row_no AS source_row_no
FROM c
WHERE fields <> ''
  AND NOT EXISTS (SELECT 1 FROM silver_audit_trail_change_log g
                  WHERE g.lan = c.lan AND g.change_date > c.prev_tape AND g.change_date <= c.tape
                    AND upper(g.field_changed) NOT IN ('CUSTOMER_EMAIL', 'LOAN_STATUS'))
