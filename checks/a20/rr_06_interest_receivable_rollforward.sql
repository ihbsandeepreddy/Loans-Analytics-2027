-- RR-06 Interest Receivable Rollforward: per LAN and tape, opening + income - collected -
-- reversed = closing receivable, and the closing must agree to the EAD accrued interest.
-- requires: interest_file, ead
-- param tolerance_abs = 1
SELECT i.lan AS entity_id, i.tape AS as_on_date,
       i.opening_accrued_interest + i.interest_income - i.interest_collected - i.interest_reversed AS expected,
       i.accrued_interest AS actual,
       i.accrued_interest - (i.opening_accrued_interest + i.interest_income - i.interest_collected - i.interest_reversed)
         AS difference,
       e.accrued_interest AS ead_accrued_interest, i.opening_accrued_interest AS amount_at_risk,
       CASE WHEN abs(i.opening_accrued_interest + i.interest_income - i.interest_collected
                     - i.interest_reversed - i.accrued_interest) > {{tolerance_abs}}
            THEN 'receivable does not roll forward' ELSE 'closing differs from EAD' END AS reason,
       i._row_no AS source_row_no
FROM v_int i LEFT JOIN v_ead e ON e.lan = i.lan AND e.tape = i.tape
WHERE abs(i.opening_accrued_interest + i.interest_income - i.interest_collected - i.interest_reversed
          - i.accrued_interest) > {{tolerance_abs}}
   OR abs(i.accrued_interest - e.accrued_interest) > {{tolerance_abs}}
