-- BR-02 Shared Identifiers: customers who share a bank account, mobile, address, PAN or
-- email (compared as tokens) with another customer. Sharing two or more identifiers, or one
-- identifier across three or more customers, is High; otherwise Medium (family members
-- often share an address or mobile).
-- requires: customer_master
WITH x AS (
  SELECT customer_id, field, v FROM (UNPIVOT (SELECT customer_id, bank_account_no, mobile_no, address, pan, email
                                             FROM v_customer)
                                     ON bank_account_no, mobile_no, address, pan, email INTO NAME field VALUE v)
  WHERE v IS NOT NULL),
g AS (SELECT field, v, count(DISTINCT customer_id) AS n FROM x GROUP BY ALL HAVING count(DISTINCT customer_id) > 1),
c AS (
  SELECT x.customer_id, string_agg(x.field, ', ' ORDER BY x.field) AS shared_fields, count(*) AS n_fields,
         max(g.n) AS max_group
  FROM x JOIN g USING (field, v) GROUP BY x.customer_id)
SELECT customer_id AS entity_id, 'customer' AS entity_type, shared_fields, max_group AS customers_sharing,
       'identifier shared with another customer' AS reason,
       CASE WHEN n_fields >= 2 OR max_group >= 3 THEN 'High' ELSE 'Medium' END AS severity
FROM c
