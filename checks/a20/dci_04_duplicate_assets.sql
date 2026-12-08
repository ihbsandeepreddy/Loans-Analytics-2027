-- DCI-04 Duplicate Assets: one asset (chassis / engine / asset ID) financed under more
-- than one active LAN, or the same customer with the same amount and date on two active
-- LANs.
-- requires: loan_master
WITH a AS (SELECT * FROM v_loan WHERE loan_status = 'ACTIVE'),
by_asset AS (
  SELECT lan AS entity_id, asset_id, customer_id, disbursed_amount, disbursement_date,
         'asset ' || asset_id || ' on ' || count(*) OVER (PARTITION BY asset_id) || ' active LANs'
           AS reason,
         count(*) OVER (PARTITION BY asset_id) AS n
  FROM a WHERE asset_id IS NOT NULL),
by_terms AS (
  SELECT lan AS entity_id, asset_id, customer_id, disbursed_amount, disbursement_date,
         'same customer, amount and date on ' ||
           count(*) OVER (PARTITION BY customer_id, disbursed_amount, disbursement_date) ||
           ' active LANs' AS reason,
         count(*) OVER (PARTITION BY customer_id, disbursed_amount, disbursement_date) AS n
  FROM a WHERE customer_id IS NOT NULL)
SELECT entity_id, asset_id, customer_id, disbursed_amount, disbursement_date, reason
FROM by_asset WHERE n > 1
UNION
SELECT entity_id, asset_id, customer_id, disbursed_amount, disbursement_date, reason
FROM by_terms WHERE n > 1
