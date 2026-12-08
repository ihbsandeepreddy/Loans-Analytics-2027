-- RR-01 Principal Rollforward: per LAN and tape, opening + disbursed in the month -
-- principal collected in the month = closing outstanding; and opening = previous tape's
-- closing. Also the portfolio total per tape.
-- requires: ead, collection_report
-- param tolerance_abs = 1
WITH e AS (
  SELECT e.*, lag(e.outstanding_principal) OVER w AS prev_closing, lag(e.tape) OVER w AS prev_tape,
         last_day(e.tape - INTERVAL 1 MONTH) AS m0
  FROM v_ead e WINDOW w AS (PARTITION BY lan ORDER BY tape)),
c AS (
  SELECT e.lan, e.tape, coalesce(sum(r.principal_allocated), 0) AS principal_collected
  FROM e LEFT JOIN silver_collection_report r
    ON r.lan = e.lan AND r.receipt_date > e.m0 AND r.receipt_date <= e.tape
       AND coalesce(r.receipt_status, 'CLEARED') <> 'BOUNCED'
  GROUP BY e.lan, e.tape),
x AS (
  SELECT e.lan, e.tape, e.opening_principal, e.outstanding_principal, e.prev_closing, e._row_no,
         CASE WHEN e.disbursement_date > e.m0 AND e.disbursement_date <= e.tape THEN e.disbursed_amount ELSE 0 END
           AS disbursed_in_month, c.principal_collected
  FROM e JOIN c USING (lan, tape))
SELECT lan AS entity_id, tape AS as_on_date,
       opening_principal + disbursed_in_month - principal_collected AS expected,
       outstanding_principal AS actual,
       outstanding_principal - (opening_principal + disbursed_in_month - principal_collected) AS difference,
       opening_principal, disbursed_in_month, principal_collected, prev_closing,
       CASE WHEN abs(outstanding_principal - (opening_principal + disbursed_in_month - principal_collected)) > {{tolerance_abs}}
            THEN 'closing does not roll forward' ELSE 'opening differs from previous closing' END AS reason,
       abs(outstanding_principal - (opening_principal + disbursed_in_month - principal_collected)) AS amount_at_risk,
       _row_no AS source_row_no
FROM x
WHERE abs(outstanding_principal - (opening_principal + disbursed_in_month - principal_collected)) > {{tolerance_abs}}
   OR (prev_closing IS NOT NULL AND abs(opening_principal - prev_closing) > {{tolerance_abs}})
