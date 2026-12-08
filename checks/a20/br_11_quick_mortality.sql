-- BR-11 Quick Mortality: loans that became NPA within quick_mortality_days of
-- disbursement (NPA date from the NPA Report, else the first NPA tape), with branch,
-- dealer and product for clustering.
-- requires: loan_master, ead
WITH n AS (
  SELECT lan, min(tape) AS first_npa_tape FROM v_ead WHERE npa_flag GROUP BY lan),
r AS (SELECT lan, min(npa_date) AS npa_date FROM v_npa WHERE npa_date IS NOT NULL GROUP BY lan)
SELECT l.lan AS entity_id, l.disbursement_date, coalesce(r.npa_date, n.first_npa_tape) AS npa_date,
       days(l.disbursement_date, coalesce(r.npa_date, n.first_npa_tape)) AS days_to_npa,
       l.branch_code, l.dealer_code, l.product_code, l.disbursed_amount AS amount_at_risk,
       'NPA within a year of disbursement' AS reason
FROM v_loan l LEFT JOIN n USING (lan) LEFT JOIN r USING (lan)
WHERE coalesce(r.npa_date, n.first_npa_tape) IS NOT NULL
  AND days(l.disbursement_date, coalesce(r.npa_date, n.first_npa_tape)) <= {{quick_mortality_days}}
