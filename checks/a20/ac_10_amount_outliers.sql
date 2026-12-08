-- AC-10 Amount Outliers: the top top_pct % of loans by amount within each product, and
-- sanctions just below an approval authority limit (within near_authority_limit_pct).
-- Leads for the auditor; not exceptions in themselves.
-- requires: loan_master
-- param near_authority_limit_pct = 2
WITH l AS (
  SELECT *, percent_rank() OVER (PARTITION BY product_code ORDER BY disbursed_amount) AS pr FROM v_loan),
lim AS (SELECT DISTINCT max_sanction_amount AS lim FROM silver_authority_matrix WHERE max_sanction_amount > 0)
SELECT lan AS entity_id, product_code, disbursed_amount, sanction_amount,
       'top ' || {{top_pct}} || '% by amount in ' || product_code AS reason, 'Low' AS severity
FROM l WHERE pr >= 1 - {{top_pct}} / 100.0
UNION ALL
SELECT lan, product_code, disbursed_amount, sanction_amount,
       'sanction just below authority limit ' || lim.lim, 'Medium'
FROM v_loan JOIN lim ON sanction_amount < lim.lim
  AND sanction_amount >= lim.lim * (1 - {{near_authority_limit_pct}} / 100.0)
