-- RE-02 Repossession to Sale: days from repossession to sale (or to the reporting date if
-- unsold) above max_holding_days; sale value below min_sale_to_valuation_pct of the
-- valuation; and the loss on sale (outstanding - proceeds).
-- requires: repossession_register
-- param max_holding_days = 90
-- param min_sale_to_valuation_pct = 70
WITH r AS (
  SELECT *, date_diff('day', repossession_date, coalesce(sale_date, {{as_on_date}})) AS held_days FROM silver_repossession_register)
SELECT lan AS entity_id, repossession_date, sale_date, held_days, valuation_amount AS expected, sale_proceeds_amount AS actual,
       sale_proceeds_amount - valuation_amount AS difference, outstanding_principal - coalesce(sale_proceeds_amount, 0) AS loss_on_sale,
       outstanding_principal AS amount_at_risk,
       array_to_string(list_filter([
         CASE WHEN sale_date IS NULL AND held_days > {{max_holding_days}} THEN 'asset held ' || held_days || ' days unsold: check its valuation' END,
         CASE WHEN sale_date IS NOT NULL AND held_days > {{max_holding_days}} THEN 'sold ' || held_days || ' days after repossession' END,
         CASE WHEN sale_proceeds_amount < valuation_amount * {{min_sale_to_valuation_pct}} / 100
              THEN 'sold at ' || round(sale_proceeds_amount * 100 / valuation_amount) || '% of the valuation' END], lambda v: v IS NOT NULL), '; ') AS reason,
       CASE WHEN sale_proceeds_amount < valuation_amount * {{min_sale_to_valuation_pct}} / 100 THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM r
WHERE held_days > {{max_holding_days}} OR sale_proceeds_amount < valuation_amount * {{min_sale_to_valuation_pct}} / 100
