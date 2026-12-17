-- RG-04 Group Exposure: borrowers linked by group ID, common guarantor or shared PAN token
-- are combined into a group; groups whose exposure exceeds group_limit_pct of Tier 1 capital
-- (tier1_capital_inr, set on the settings screen) or the largest group_list_top groups are
-- listed.
-- requires: ead, customer_master
-- param tier1_capital_inr = 0
-- param group_limit_pct = 25
-- param group_list_top = 10
WITH e AS (
  SELECT customer_id, sum(outstanding_principal) AS pos FROM v_ead WHERE tape = {{as_on_date}} GROUP BY 1),
c AS (
  SELECT customer_id, coalesce(nullif(group_id, ''), 'G:' || nullif(guarantor_id, ''), 'P:' || pan, customer_id) AS grp
  FROM v_customer),
g AS (
  SELECT grp, count(DISTINCT e.customer_id) AS borrowers, sum(pos) AS pos
  FROM e JOIN c USING (customer_id) GROUP BY 1 HAVING count(DISTINCT e.customer_id) > 1),
r AS (SELECT *, row_number() OVER (ORDER BY pos DESC) AS rk FROM g)
SELECT grp AS entity_id, 'customer_group' AS entity_type, borrowers, pos AS amount_at_risk,
       CASE WHEN {{tier1_capital_inr}} > 0 THEN round(pos * 100.0 / {{tier1_capital_inr}}, 2) END AS pct_of_tier1,
       CASE WHEN {{tier1_capital_inr}} > 0 AND pos > {{tier1_capital_inr}} * {{group_limit_pct}} / 100
            THEN 'group exposure above the concentration limit of Tier 1 capital'
            ELSE 'largest linked-borrower group: confirm the group is aggregated for limits' END AS reason,
       CASE WHEN {{tier1_capital_inr}} > 0 AND pos > {{tier1_capital_inr}} * {{group_limit_pct}} / 100
            THEN 'High' ELSE 'Low' END AS severity
FROM r
WHERE rk <= {{group_list_top}} OR ({{tier1_capital_inr}} > 0 AND pos > {{tier1_capital_inr}} * {{group_limit_pct}} / 100)
