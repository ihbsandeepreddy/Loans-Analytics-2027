-- BR-07 Quick Closures: loans closed within quick_closure_days of disbursement (possible
-- round-tripping), and months whose last spike_days of disbursements carry spike_share_pct
-- or more of the month's amount.
-- requires: loan_master, closed_loan_list
-- param spike_days = 3
-- param spike_share_pct = 30
WITH q AS (
  SELECT c.lan, l.disbursement_date, c.closure_date, c.closure_type, l.disbursed_amount,
         days(l.disbursement_date, c.closure_date) AS days_open
  FROM silver_closed_loan_list c JOIN v_loan l USING (lan)
  WHERE days(l.disbursement_date, c.closure_date) <= {{quick_closure_days}}),
m AS (
  SELECT date_trunc('month', disbursement_date) AS mth, sum(disbursed_amount) AS total,
         sum(disbursed_amount) FILTER (WHERE disbursement_date > last_day(disbursement_date)
                                              - to_days(CAST({{spike_days}} AS INTEGER))) AS month_end_amt
  FROM v_loan WHERE disbursement_date BETWEEN {{period_start}} AND {{period_end}} GROUP BY ALL)
SELECT lan AS entity_id, 'lan' AS entity_type, disbursement_date, closure_date, closure_type, days_open,
       disbursed_amount AS amount_at_risk, 'closed soon after disbursement' AS reason, 'Medium' AS severity
FROM q
UNION ALL
SELECT 'month|' || strftime(mth, '%Y-%m'), 'segment', NULL, NULL, NULL, NULL, month_end_amt,
       'month-end disbursement spike (' || round(month_end_amt / total * 100, 1) || '% of the month)', 'Medium'
FROM m WHERE month_end_amt / nullif(total, 0) * 100 >= {{spike_share_pct}}
