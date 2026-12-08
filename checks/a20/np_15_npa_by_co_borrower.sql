-- NP-15 NPA by Co-borrower: loans guaranteed by (or co-borrowed with) a person who has an
-- NPA loan of their own, and NPA loans whose guarantor carries standard loans. Linked
-- exposure to consider in classification and provisioning (parameterised by policy).
-- requires: customer_master, ead
WITH last AS (SELECT * FROM v_ead WHERE tape = {{as_on_date}}),
npa_c AS (SELECT DISTINCT customer_id FROM last WHERE npa_flag),
g AS (SELECT customer_id, guarantor_id FROM v_customer WHERE guarantor_id IS NOT NULL)
SELECT e.lan AS entity_id, e.customer_id, g.guarantor_id, e.dpd, e.npa_flag,
       e.outstanding_principal AS amount_at_risk,
       'guarantor / co-borrower has an NPA loan' AS reason, 'Low' AS severity
FROM last e JOIN g USING (customer_id)
WHERE g.guarantor_id IN (SELECT customer_id FROM npa_c) AND NOT coalesce(e.npa_flag, FALSE)
UNION ALL
SELECT e.lan, e.customer_id, g.guarantor_id, e.dpd, e.npa_flag, e.outstanding_principal,
       'guarantor of this NPA loan has standard loans', 'Low'
FROM last e JOIN g USING (customer_id)
WHERE e.npa_flag AND g.guarantor_id IN (SELECT customer_id FROM last WHERE NOT npa_flag)
