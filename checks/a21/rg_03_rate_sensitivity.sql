-- RG-03 Rate Sensitivity: each live loan placed by repricing date (fixed rate: maturity;
-- floating: next reset). Buckets are listed for agreement to the interest rate sensitivity
-- statement (Low). Floating-rate loans with no future reset date are flagged.
-- requires: ead, loan_master
WITH l AS (
  SELECT e.lan, e.outstanding_principal, m.rate_type, m.next_reset_date, m.maturity_date,
         CASE WHEN upper(m.rate_type) LIKE 'FLOAT%' THEN m.next_reset_date ELSE m.maturity_date END AS reprice
  FROM v_ead e JOIN v_loan m USING (lan) WHERE e.tape = {{as_on_date}}),
g AS (
  SELECT CASE WHEN reprice IS NULL THEN '00. No repricing date'
              WHEN days({{as_on_date}}, reprice) <= 30 THEN '01. Up to 1 month'
              WHEN days({{as_on_date}}, reprice) <= 90 THEN '02. Over 1 to 3 months'
              WHEN days({{as_on_date}}, reprice) <= 180 THEN '03. Over 3 to 6 months'
              WHEN days({{as_on_date}}, reprice) <= 365 THEN '04. Over 6 months to 1 year'
              WHEN days({{as_on_date}}, reprice) <= 1095 THEN '05. Over 1 to 3 years'
              WHEN days({{as_on_date}}, reprice) <= 1825 THEN '06. Over 3 to 5 years'
              ELSE '07. Over 5 years' END AS bucket,
         sum(outstanding_principal) AS pos, count(*) AS loans FROM l GROUP BY 1)
SELECT bucket AS entity_id, 'portfolio' AS entity_type, pos AS actual, loans, pos AS amount_at_risk,
       'recomputed repricing bucket: agree to the interest rate sensitivity statement' AS reason, 'Low' AS severity
FROM g
UNION ALL
SELECT lan, 'lan', NULL, NULL, outstanding_principal,
       'floating-rate loan with no next reset date after the reporting date', 'Medium'
FROM l WHERE upper(rate_type) LIKE 'FLOAT%' AND (next_reset_date IS NULL OR next_reset_date <= {{as_on_date}})
