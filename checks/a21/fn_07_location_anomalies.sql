-- FN-07 Location Anomalies: borrower's KYC state differs from the branch's state; borrower PIN
-- in a different postal region (first two digits) from the branch PIN, as a proxy for being
-- beyond the servicing radius when no geocodes are loaded; and addresses with
-- max_loans_per_address or more borrowers.
-- requires: customer_master, branch_master, loan_master
-- param max_loans_per_address = 4
WITH l AS (SELECT DISTINCT ON (customer_id) customer_id, branch_code FROM v_loan ORDER BY customer_id, disbursement_date DESC),
x AS (
  SELECT c.customer_id, c.state, c.pin_code, c.address, c._row_no, b.state AS branch_state, b.branch_pin_code, l.branch_code
  FROM v_customer c JOIN l USING (customer_id) JOIN silver_branch_master b USING (branch_code)),
dense AS (SELECT address, count(*) AS n FROM v_customer WHERE address IS NOT NULL GROUP BY 1 HAVING count(*) >= {{max_loans_per_address}})
SELECT customer_id AS entity_id, 'customer' AS entity_type, branch_code, branch_state AS expected, state AS actual,
       CASE WHEN upper(trim(state)) <> upper(trim(branch_state)) THEN 'borrower''s KYC state differs from the branch state'
            ELSE 'borrower''s PIN is in a different postal region from the branch' END AS reason,
       CASE WHEN upper(trim(state)) <> upper(trim(branch_state)) THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM x WHERE upper(trim(state)) <> upper(trim(branch_state))
   OR left(CAST(pin_code AS VARCHAR), 2) <> left(CAST(branch_pin_code AS VARCHAR), 2)
UNION ALL
SELECT c.customer_id, 'customer', NULL, NULL, CAST(d.n AS VARCHAR),
       d.n || ' borrowers at the same address', 'Medium', c._row_no
FROM v_customer c JOIN dense d USING (address)
