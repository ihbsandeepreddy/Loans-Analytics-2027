-- II-07 Zero Interest: active performing loans (DPD 0, not NPA) with outstanding and zero
-- interest for the month; and interest on loans with no outstanding.
-- requires: ead, interest_file
SELECT i.lan AS entity_id, i.tape AS as_on_date, e.outstanding_principal, i.interest_income AS actual,
       e.outstanding_principal AS amount_at_risk,
       CASE WHEN coalesce(e.outstanding_principal, 0) <= 0 THEN 'interest on zero outstanding'
            ELSE 'performing loan with zero interest' END AS reason,
       i._row_no AS source_row_no
FROM v_int i LEFT JOIN v_ead e ON e.lan = i.lan AND e.tape = i.tape
WHERE (NOT coalesce(e.npa_flag, FALSE) AND e.dpd = 0 AND e.outstanding_principal > 0
       AND coalesce(i.interest_income, 0) = 0)
   OR (coalesce(e.outstanding_principal, 0) <= 0 AND i.interest_income > 0 AND e.lan IS NOT NULL)
