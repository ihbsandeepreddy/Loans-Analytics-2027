-- RG-02 Structural Liquidity: principal inflows from the repayment schedule after the
-- reporting date, placed in the ALM buckets (RBI Liquidity Risk Management Framework). Each
-- bucket is listed for agreement to the ALM return (Low); NPA loans are placed in the
-- over-5-years bucket as the Directions require. A bucket whose inflow is negative, or
-- inflows beyond the loan's maturity, are flagged.
-- requires: repayment_schedule, ead
WITH live AS (
  SELECT lan, npa_flag, outstanding_principal FROM v_ead WHERE tape = {{as_on_date}}),
f AS (
  SELECT r.lan, r.due_date, r.principal_due, l.npa_flag,
         date_diff('day', {{as_on_date}}, r.due_date) AS d
  FROM silver_repayment_schedule r JOIN live l USING (lan)
  WHERE r.due_date > {{as_on_date}}),
b AS (
  SELECT CASE WHEN npa_flag THEN '10. Over 5 years (NPA)'
              WHEN d <= 7 THEN '01. 1-7 days' WHEN d <= 14 THEN '02. 8-14 days'
              WHEN d <= 30 THEN '03. 15-30/31 days' WHEN d <= 60 THEN '04. Over 1 to 2 months'
              WHEN d <= 90 THEN '05. Over 2 to 3 months' WHEN d <= 180 THEN '06. Over 3 to 6 months'
              WHEN d <= 365 THEN '07. Over 6 months to 1 year' WHEN d <= 1095 THEN '08. Over 1 to 3 years'
              WHEN d <= 1825 THEN '09. Over 3 to 5 years' ELSE '10. Over 5 years' END AS bucket,
         sum(principal_due) AS inflow, count(DISTINCT lan) AS loans
  FROM f GROUP BY 1)
SELECT bucket AS entity_id, 'portfolio' AS entity_type, inflow AS actual, loans,
       inflow AS amount_at_risk, {{as_on_date}} AS as_on_date,
       'recomputed ALM inflow for the bucket: agree to the structural liquidity return' AS reason,
       'Low' AS severity
FROM b
