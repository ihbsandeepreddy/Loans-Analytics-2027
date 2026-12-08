-- RR-14 Write-off Amount vs Previous POS: write-offs in the period above the principal
-- outstanding in the last tape before the write-off.
-- requires: write_off_register, ead
-- param tolerance_abs = 1
WITH w AS (SELECT * FROM silver_write_off_register WHERE write_off_date >= {{period_start}}),
p AS (
  SELECT w.lan, w.write_off_date, w.write_off_amount, w._row_no,
         arg_max(e.outstanding_principal, e.tape) AS prev_pos, max(e.tape) AS prev_tape
  FROM w JOIN v_ead e ON e.lan = w.lan AND e.tape < w.write_off_date GROUP BY ALL)
SELECT lan AS entity_id, prev_tape AS as_on_date, prev_pos AS expected, write_off_amount AS actual,
       write_off_amount - prev_pos AS difference, write_off_amount AS amount_at_risk,
       _row_no AS source_row_no
FROM p WHERE write_off_amount > prev_pos + {{tolerance_abs}}
