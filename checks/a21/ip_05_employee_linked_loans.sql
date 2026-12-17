-- IP-05 Employee-linked Loans: employees' mobile numbers, addresses and bank accounts (HR
-- Master, compared as tokens) matched to borrowers' and to disbursement beneficiary accounts.
-- Matches need approval as related-party or staff loans and arm's-length terms.
-- requires: hr_master, customer_master
WITH hr AS (SELECT maker_id, mobile_no, address, bank_account_no FROM silver_hr_master),
c AS (SELECT customer_id, mobile_no, address, bank_account_no, _row_no FROM v_customer),
m AS (
  SELECT c.customer_id, h.maker_id, 'mobile' AS matched_on, c._row_no FROM c JOIN hr h ON h.mobile_no = c.mobile_no
  UNION ALL SELECT c.customer_id, h.maker_id, 'address', c._row_no FROM c JOIN hr h ON h.address = c.address
  UNION ALL SELECT c.customer_id, h.maker_id, 'bank account', c._row_no FROM c JOIN hr h ON h.bank_account_no = c.bank_account_no
  UNION ALL SELECT d.customer_id, h.maker_id, 'disbursement account', d._row_no
  FROM silver_disbursement_report d JOIN hr h ON h.bank_account_no = d.bank_account_no WHERE d.customer_id IS NOT NULL),
e AS (SELECT customer_id, sum(outstanding_principal) AS pos FROM v_ead WHERE tape = {{as_on_date}} GROUP BY 1)
SELECT m.customer_id AS entity_id, 'customer' AS entity_type, string_agg(DISTINCT m.maker_id, ', ') AS employee,
       string_agg(DISTINCT m.matched_on, ', ') AS matched_on, any_value(e.pos) AS amount_at_risk,
       'borrower linked to an employee: check approval and terms' AS reason,
       CASE WHEN bool_or(m.matched_on LIKE '%account') THEN 'High' ELSE 'Medium' END AS severity,
       min(m._row_no) AS source_row_no
FROM m LEFT JOIN e USING (customer_id) GROUP BY 1
