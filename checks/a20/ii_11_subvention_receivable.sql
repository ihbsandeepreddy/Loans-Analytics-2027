-- II-11 Subvention Receivable: subvention = scheme % x loan amount (subvention_scheme_pct
-- or the loan's subvention_pct).
-- requires: loan_master
-- param tolerance_abs = 1
SELECT lan AS entity_id, product_code, coalesce({{subvention_scheme_pct}}, subvention_pct) AS scheme_pct,
       round(disbursed_amount * coalesce({{subvention_scheme_pct}}, subvention_pct) / 100, 2) AS expected,
       subvention_amount AS actual,
       subvention_amount - round(disbursed_amount * coalesce({{subvention_scheme_pct}}, subvention_pct) / 100, 2) AS difference,
       disbursed_amount AS amount_at_risk, _row_no AS source_row_no
FROM v_loan
WHERE coalesce(subvention_amount, 0) > 0
  AND abs(subvention_amount - disbursed_amount * coalesce({{subvention_scheme_pct}}, subvention_pct, 0) / 100) > {{tolerance_abs}}
