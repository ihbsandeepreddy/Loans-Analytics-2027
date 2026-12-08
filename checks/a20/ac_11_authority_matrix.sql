-- AC-11 Authority Matrix: sanction amount above the limit of the approval level that
-- sanctioned it.
-- requires: loan_master, authority_matrix
SELECT l.lan AS entity_id, l.approval_level, l.sanction_approver_id, a.max_sanction_amount AS expected,
       l.sanction_amount AS actual, l.sanction_amount - a.max_sanction_amount AS difference,
       l.sanction_amount AS amount_at_risk, l._row_no AS source_row_no
FROM v_loan l JOIN silver_authority_matrix a
  ON a.approval_level = l.approval_level AND (a.product_code IS NULL OR a.product_code = l.product_code)
WHERE l.sanction_amount > a.max_sanction_amount
