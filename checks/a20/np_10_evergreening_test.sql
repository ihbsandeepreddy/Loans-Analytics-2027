-- NP-10 Evergreening Test: a new loan to a borrower whose other loan was overdue (DPD above
-- overdue_dpd) or NPA at a tape within evergreening_period_days before, or the month after,
-- the new disbursement; a loan closed within 7 days of a new loan to the
-- same borrower (closed from the proceeds); a fresh loan within the cooling period after
-- a settlement.
-- requires: loan_master, ead
-- param evergreening_period_days = 90
-- param cooling_period_days = 365
-- param overdue_dpd = 0
WITH od AS (SELECT lan, customer_id, tape, dpd, npa_flag FROM v_ead WHERE dpd > {{overdue_dpd}} OR npa_flag),
n AS (SELECT lan, customer_id, disbursement_date, disbursed_amount FROM v_loan)
SELECT n.lan AS entity_id, n.customer_id, n.disbursement_date, o.lan AS linked_lan, max(o.dpd) AS linked_dpd,
       n.disbursed_amount AS amount_at_risk, 'new loan while another loan of the borrower is overdue' AS reason
FROM n JOIN od o ON o.customer_id = n.customer_id AND o.lan <> n.lan
  AND o.tape <= n.disbursement_date + INTERVAL 31 DAY
  AND o.tape >= n.disbursement_date - to_days(CAST({{evergreening_period_days}} AS INTEGER))
GROUP BY ALL
UNION ALL
SELECT n.lan, n.customer_id, n.disbursement_date, c.lan, NULL, n.disbursed_amount,
       'another loan of the borrower closed within 7 days of this disbursement'
FROM n JOIN v_loan o ON o.customer_id = n.customer_id AND o.lan <> n.lan
JOIN silver_closed_loan_list c ON c.lan = o.lan
WHERE abs(days(n.disbursement_date, c.closure_date)) <= 7 AND c.closure_date >= n.disbursement_date
UNION ALL
SELECT n.lan, n.customer_id, n.disbursement_date, c.lan, NULL, n.disbursed_amount,
       'fresh loan within the cooling period after a settlement'
FROM n JOIN v_loan o ON o.customer_id = n.customer_id AND o.lan <> n.lan
JOIN silver_closed_loan_list c ON c.lan = o.lan AND c.closure_type = 'SETTLEMENT'
WHERE n.disbursement_date > c.closure_date
  AND days(c.closure_date, n.disbursement_date) <= {{cooling_period_days}}
