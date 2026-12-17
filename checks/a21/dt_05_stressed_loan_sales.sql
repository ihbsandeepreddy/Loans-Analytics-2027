-- DT-05 Stressed Loan Sales: for loans sold (to ARCs or others) the sale value against net
-- book value (principal - provision on the last tape before the sale); security receipts
-- valued above the sale proceeds; and borrowers of transferred loans given a new loan after
-- the transfer (possible buy-back or evergreening).
-- requires: assignment_register
WITH a AS (SELECT * FROM silver_assignment_register),
nbv AS (
  SELECT a.lan, (SELECT arg_max(e.outstanding_principal - coalesce(e.provision_amount, 0), e.tape) FROM v_ead e
                 WHERE e.lan = a.lan AND e.tape < a.assignment_date) AS nbv
  FROM a),
re AS (
  SELECT a.lan, min(m.lan) AS new_lan, min(m.disbursement_date) AS new_date
  FROM a JOIN v_loan m ON m.customer_id = a.customer_id AND m.lan <> a.lan AND m.disbursement_date > a.assignment_date
  WHERE upper(a.assignment_type) NOT IN ('DA', 'CO-LENDING', 'COLENDING') GROUP BY 1)
SELECT a.lan AS entity_id, a.assignment_type, n.nbv AS expected, a.sale_proceeds_amount AS actual, a.sale_proceeds_amount - n.nbv AS difference,
       a.sr_value_amount, a.outstanding_principal AS amount_at_risk, r.new_lan,
       array_to_string(list_filter([
         CASE WHEN a.sale_proceeds_amount < n.nbv THEN 'sold below net book value (loss on sale)' END,
         CASE WHEN a.sr_value_amount > a.sale_proceeds_amount THEN 'security receipts carried above the sale value' END,
         CASE WHEN r.new_lan IS NOT NULL THEN 'borrower given a new loan after the transfer' END], lambda v: v IS NOT NULL), '; ') AS reason,
       CASE WHEN r.new_lan IS NOT NULL OR a.sr_value_amount > a.sale_proceeds_amount THEN 'High' ELSE 'Medium' END AS severity,
       a._row_no AS source_row_no
FROM a JOIN nbv n USING (lan) LEFT JOIN re r USING (lan)
WHERE upper(a.assignment_type) NOT IN ('DA', 'CO-LENDING', 'COLENDING')
  AND (a.sale_proceeds_amount < n.nbv OR a.sr_value_amount > a.sale_proceeds_amount OR r.new_lan IS NOT NULL)
