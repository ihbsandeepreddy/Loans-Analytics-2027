-- BR-04 Early Defaults: loans that reached early_default_dpd within
-- early_default_window_months of disbursement, with branch and dealer for clustering.
-- requires: ead, loan_master
WITH e AS (
  SELECT e.lan, e.tape, e.dpd, l.disbursement_date, l.branch_code, l.dealer_code, l.product_code,
         l.disbursed_amount
  FROM v_ead e JOIN v_loan l USING (lan)
  WHERE e.dpd > {{early_default_dpd}}
    AND e.tape <= l.disbursement_date + to_months(CAST({{early_default_window_months}} AS INTEGER)))
SELECT lan AS entity_id, min(tape) AS as_on_date, max(dpd) AS max_dpd, any_value(disbursement_date) AS disbursement_date,
       any_value(branch_code) AS branch_code, any_value(dealer_code) AS dealer_code,
       any_value(product_code) AS product_code, any_value(disbursed_amount) AS amount_at_risk,
       'early default' AS reason
FROM e GROUP BY lan
