-- RE-04 NACH Bounce Analysis: bounce rate by sponsor bank and month, and by product for
-- first presentations. Bank-months with min_presentations or more whose bounce rate exceeds
-- spike_multiple x the overall rate are listed (mandate or processing issues), with the rate
-- for each bank listed for the working paper.
-- requires: nach_presentation_report
-- param spike_multiple = 2
-- param min_presentations = 20
WITH n AS (
  SELECT p.*, upper(receipt_status) LIKE 'BOUNCE%' OR upper(receipt_status) LIKE 'FAIL%' OR upper(receipt_status) = 'RETURNED' AS bounced,
         row_number() OVER (PARTITION BY lan ORDER BY presentation_date) = 1 AS first_pres, m.product_code
  FROM silver_nach_presentation_report p LEFT JOIN v_loan m USING (lan)),
o AS (SELECT avg(bounced::INT) * 100 AS rate FROM n),
bm AS (SELECT nach_bank, strftime(presentation_date, '%Y-%m') AS m, count(*) AS k, avg(bounced::INT) * 100 AS rate FROM n GROUP BY ALL),
fp AS (SELECT product_code, count(*) AS k, avg(bounced::INT) * 100 AS rate FROM n WHERE first_pres GROUP BY 1)
SELECT nach_bank || '|' || m AS entity_id, 'segment' AS entity_type, round(o.rate, 2) AS expected, round(bm.rate, 2) AS actual,
       k AS presentations, 'bounce spike at the sponsor bank: check mandate or processing issues' AS reason, 'Medium' AS severity
FROM bm, o WHERE k >= {{min_presentations}} AND bm.rate > {{spike_multiple}} * o.rate
UNION ALL
SELECT 'First presentation|' || coalesce(product_code, '?'), 'segment', round(o.rate, 2), round(fp.rate, 2), k,
       'first-presentation bounces high for the product: check onboarding and mandates', 'Medium'
FROM fp, o WHERE k >= {{min_presentations}} AND fp.rate > {{spike_multiple}} * o.rate
