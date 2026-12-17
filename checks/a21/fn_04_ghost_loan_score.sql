-- FN-04 Ghost-loan Score: one point each for no repayment ever received (loan at least
-- min_months_on_book old), contact details shared with another customer, disbursed to an
-- account other than the borrower's own on a direct loan, address shared by several
-- borrowers, and over 30 DPD. Loans scoring min_score or more are ranked for confirmation or
-- field verification.
-- requires: ead, customer_master, disbursement_report
-- param min_score = 2
-- param min_months_on_book = 2
WITH e AS (SELECT lan, customer_id, dpd, outstanding_principal, disbursement_date, _row_no FROM v_ead WHERE tape = {{as_on_date}}),
paid AS (SELECT DISTINCT lan FROM silver_collection_report WHERE receipt_amount > 0),
mob AS (SELECT mobile_no FROM v_customer WHERE mobile_no IS NOT NULL GROUP BY 1 HAVING count(*) > 1),
adr AS (SELECT address FROM v_customer WHERE address IS NOT NULL GROUP BY 1 HAVING count(*) > 2),
d AS (SELECT lan, any_value(bank_account_no) AS acct, any_value(dealer_code) AS dealer FROM silver_disbursement_report GROUP BY 1),
x AS (
  SELECT e.*, list_filter([
           CASE WHEN e.lan NOT IN (SELECT lan FROM paid) AND mdiff(e.disbursement_date, {{as_on_date}}) >= {{min_months_on_book}} THEN 'no repayment ever received' END,
           CASE WHEN c.mobile_no IN (SELECT mobile_no FROM mob) THEN 'mobile shared with another customer' END,
           CASE WHEN coalesce(d.dealer, 'DIRECT') = 'DIRECT' AND d.acct IS DISTINCT FROM c.bank_account_no AND d.lan IS NOT NULL
                THEN 'disbursed to an account not the borrower''s' END,
           CASE WHEN c.address IN (SELECT address FROM adr) THEN 'address shared by several borrowers' END,
           CASE WHEN e.dpd > 30 THEN 'over 30 DPD' END], lambda v: v IS NOT NULL) AS flags
  FROM e LEFT JOIN v_customer c ON c.customer_id = e.customer_id LEFT JOIN d ON d.lan = e.lan)
SELECT lan AS entity_id, customer_id, len(flags) AS score, array_to_string(flags, '; ') AS indicators,
       outstanding_principal AS amount_at_risk, 'ghost-loan indicators: confirm the borrower exists' AS reason,
       CASE WHEN len(flags) >= {{min_score}} + 1 THEN 'High' ELSE 'Medium' END AS severity, _row_no AS source_row_no
FROM x WHERE len(flags) >= {{min_score}}
