-- RG-07 MFI Limits (RBI microfinance Directions, 2022): microfinance borrowers whose annual
-- household income is above household_income_limit_inr, or whose monthly repayment
-- obligations (all lenders from the bureau refresh, else this NBFC's EMIs) exceed
-- max_obligation_pct of monthly household income. household_income_months says what period
-- the client's household income column covers (1 = monthly, 12 = annual).
-- requires: ead, customer_master
-- param household_income_limit_inr = 300000
-- param max_obligation_pct = 50
-- param mfi_products = ['MFI']
-- param household_income_months = 1
WITH own AS (
  SELECT e.customer_id, sum(e.outstanding_principal) AS pos, sum(m.emi_amount) AS emi
  FROM v_ead e JOIN v_loan m USING (lan)
  WHERE e.tape = {{as_on_date}} AND list_contains({{mfi_products}}, e.product_code) GROUP BY 1),
b AS (
  SELECT customer_id, arg_max(total_obligation_amount, coalesce(as_on_date, _tape_date)) AS other
  FROM silver_bureau_refresh_file GROUP BY 1),
x AS (
  SELECT o.*, c.household_income, coalesce(b.other, 0) AS other_obligation,
         greatest(o.emi, coalesce(b.other, 0)) AS obligation,
         c.household_income / {{household_income_months}} AS monthly_income
  FROM own o JOIN v_customer c USING (customer_id) LEFT JOIN b USING (customer_id))
SELECT customer_id AS entity_id, 'customer' AS entity_type, household_income, obligation AS actual,
       round(monthly_income * {{max_obligation_pct}} / 100, 2) AS expected, pos AS amount_at_risk,
       CASE WHEN monthly_income * 12 > {{household_income_limit_inr}} THEN 'household income above the microfinance limit'
            ELSE 'monthly repayment obligations above the share of household income allowed' END AS reason,
       'High' AS severity
FROM x
WHERE monthly_income * 12 > {{household_income_limit_inr}}
   OR obligation > monthly_income * {{max_obligation_pct}} / 100
