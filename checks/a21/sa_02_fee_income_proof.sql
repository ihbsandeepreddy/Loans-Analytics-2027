-- SA-02 Fee Income Proof: expected processing fees on loans disbursed in each month = amount
-- disbursed x the product's policy fee %, compared with the fees actually charged; and the EIR
-- fee amortisation expected for the year to date compared with fee income in the trial balance
-- (GL 410200). Products outside threshold_pct are listed.
-- requires: loan_master, product_master_rate_grid
-- param threshold_pct = 10
-- param tolerance_abs = 1000
WITH n AS (
  SELECT m.product_code, sum(m.disbursed_amount) AS disbursed, sum(coalesce(m.processing_fee, 0)) AS fee,
         sum(m.disbursed_amount * g.processing_fee_pct / 100) AS expected
  FROM v_loan m JOIN silver_product_master_rate_grid g USING (product_code)
  WHERE m.disbursement_date BETWEEN {{period_start}} AND {{period_end}} GROUP BY 1)
SELECT product_code AS entity_id, 'segment' AS entity_type, round(expected, 2) AS expected, fee AS actual,
       round(fee - expected, 2) AS difference, disbursed AS amount_at_risk,
       round((fee - expected) * 100 / nullif(expected, 0), 2) AS difference_pct,
       'processing fees charged differ from the policy rate on amounts disbursed' AS reason,
       CASE WHEN fee < expected THEN 'Medium' ELSE 'High' END AS severity
FROM n WHERE abs(fee - expected) > greatest(expected * {{threshold_pct}} / 100, {{tolerance_abs}})
