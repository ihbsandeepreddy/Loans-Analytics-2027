-- BR-01 Beneficiary Match: the account credited must be the borrower's own account (direct
-- loans) or the dealer's usual account (dealer-paid loans). Accounts are compared as
-- tokens. An account credited for max_customers_per_account or more different borrowers
-- that is not a dealer account is also flagged.
-- requires: disbursement_report, customer_master
-- param max_customers_per_account = 3
WITH d AS (SELECT * FROM silver_disbursement_report),
dealer_acct AS (
  SELECT dealer_code, mode(bank_account_no) AS usual_account
  FROM d WHERE dealer_code IS NOT NULL AND dealer_code <> 'DIRECT' GROUP BY dealer_code),
shared AS (
  SELECT bank_account_no, count(DISTINCT customer_id) AS customers FROM d
  WHERE bank_account_no IS NOT NULL AND bank_account_no NOT IN (SELECT usual_account FROM dealer_acct)
  GROUP BY ALL HAVING count(DISTINCT customer_id) >= {{max_customers_per_account}}),
x AS (
  SELECT d.lan, d.customer_id, d.dealer_code, d.disbursement_date, d.disbursed_amount, d.utr_no, d._row_no,
         d._load_id, s.customers,
         CASE WHEN coalesce(d.dealer_code, 'DIRECT') = 'DIRECT'
                   AND d.bank_account_no IS DISTINCT FROM c.bank_account_no THEN 'paid to an account not the borrower''s'
              WHEN coalesce(d.dealer_code, 'DIRECT') <> 'DIRECT'
                   AND d.bank_account_no IS DISTINCT FROM a.usual_account
                   AND d.bank_account_no IS DISTINCT FROM c.bank_account_no
                THEN 'paid to an account not the dealer''s or borrower''s'
              WHEN s.bank_account_no IS NOT NULL THEN 'account credited for several borrowers' END AS reason
  FROM d LEFT JOIN v_customer c ON c.customer_id = d.customer_id
  LEFT JOIN dealer_acct a ON a.dealer_code = d.dealer_code
  LEFT JOIN shared s ON s.bank_account_no = d.bank_account_no)
SELECT lan AS entity_id, 'lan' AS entity_type, customer_id, dealer_code, disbursement_date, utr_no,
       customers AS borrowers_on_account, disbursed_amount AS amount_at_risk, reason, 'High' AS severity,
       _row_no AS source_row_no, _load_id AS source_load_id
FROM x WHERE reason IS NOT NULL
