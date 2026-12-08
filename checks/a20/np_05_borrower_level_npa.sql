-- NP-05 Borrower-level NPA: at each tape, if any loan of a customer is NPA, every other
-- loan of that customer must be NPA too (IRACP borrower-level classification).
-- requires: ead
WITH c AS (
  SELECT tape, customer_id, bool_or(npa_flag) AS any_npa FROM v_ead
  WHERE customer_id IS NOT NULL GROUP BY ALL)
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.customer_id, e.dpd, e.stage,
       e.outstanding_principal AS amount_at_risk, 'borrower has an NPA loan, this loan is standard' AS reason,
       e._row_no AS source_row_no
FROM v_ead e JOIN c USING (tape, customer_id)
WHERE c.any_npa AND NOT coalesce(e.npa_flag, FALSE)
