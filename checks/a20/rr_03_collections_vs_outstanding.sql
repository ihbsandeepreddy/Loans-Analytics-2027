-- RR-03 Collections vs Outstanding: per LAN between consecutive tapes, the fall in
-- outstanding principal must equal the principal collected in the month.
-- requires: collection_report, ead
-- param tolerance_abs = 1
WITH e AS (
  SELECT lan, tape, outstanding_principal, _row_no, lag(outstanding_principal) OVER w AS prev_pos,
         lag(tape) OVER w AS prev_tape
  FROM v_ead WINDOW w AS (PARTITION BY lan ORDER BY tape)),
c AS (
  SELECT e.lan, e.tape, coalesce(sum(r.principal_allocated), 0) AS principal_collected
  FROM e LEFT JOIN silver_collection_report r
    ON r.lan = e.lan AND r.receipt_date > e.prev_tape AND r.receipt_date <= e.tape
       AND coalesce(r.receipt_status, 'CLEARED') <> 'BOUNCED'
  WHERE e.prev_tape IS NOT NULL GROUP BY e.lan, e.tape)
SELECT e.lan AS entity_id, e.tape AS as_on_date, c.principal_collected AS expected,
       e.prev_pos - e.outstanding_principal AS actual,
       (e.prev_pos - e.outstanding_principal) - c.principal_collected AS difference,
       e.outstanding_principal AS amount_at_risk, e._row_no AS source_row_no
FROM e JOIN c USING (lan, tape)
WHERE abs((e.prev_pos - e.outstanding_principal) - c.principal_collected) > {{tolerance_abs}}
