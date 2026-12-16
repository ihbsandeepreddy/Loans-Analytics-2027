-- FN-09 Dealer Fraud Indicators: the same invoice number on more than one loan, loans
-- disbursed before the invoice date, asset cost above the dealer's price list by more than
-- price_tolerance_pct, and dealers whose first-EMI default rate (over 30 DPD within three
-- months on book) or post-disbursement cancellations exceed dealer_alert_pct.
-- requires: loan_master
-- param price_tolerance_pct = 10
-- param dealer_alert_pct = 10
WITH m AS (SELECT * FROM v_loan WHERE coalesce(dealer_code, 'DIRECT') <> 'DIRECT'),
dup AS (SELECT invoice_no FROM m WHERE invoice_no IS NOT NULL GROUP BY 1 HAVING count(DISTINCT lan) > 1),
pl AS (SELECT dealer_code, max(asset_cost) AS list_price FROM silver_dealer_price_list GROUP BY 1),
fe AS (
  SELECT e.lan FROM v_ead e WHERE e.mob <= 3 AND e.dpd > 30 GROUP BY 1),
dr AS (
  SELECT dealer_code, count(*) AS n, count(*) FILTER (WHERE lan IN (SELECT lan FROM fe)) AS fpd,
         count(*) FILTER (WHERE coalesce(cancelled_flag, false)) AS cancelled, sum(disbursed_amount) AS amt
  FROM m GROUP BY 1)
SELECT m.lan AS entity_id, 'lan' AS entity_type, m.dealer_code, m.invoice_no, p.list_price AS expected, m.asset_cost AS actual,
       m.asset_cost - p.list_price AS difference, m.asset_cost AS amount_at_risk,
       array_to_string(list_filter([
         CASE WHEN m.invoice_no IN (SELECT invoice_no FROM dup) THEN 'invoice number used on another loan' END,
         CASE WHEN m.invoice_date > m.disbursement_date THEN 'disbursed before the invoice date' END,
         CASE WHEN m.asset_cost > p.list_price * (1 + {{price_tolerance_pct}} / 100) THEN 'invoice above the dealer price list' END],
         lambda v: v IS NOT NULL), '; ') AS reason,
       'High' AS severity, m._row_no AS source_row_no
FROM m LEFT JOIN pl p USING (dealer_code)
WHERE m.invoice_no IN (SELECT invoice_no FROM dup) OR m.invoice_date > m.disbursement_date
   OR m.asset_cost > p.list_price * (1 + {{price_tolerance_pct}} / 100)
UNION ALL
SELECT dealer_code, 'dealer', dealer_code, NULL, NULL, round(greatest(fpd, cancelled) * 100.0 / n, 1), NULL, amt,
       'dealer with ' || fpd || ' early defaults and ' || cancelled || ' cancellations in ' || n || ' loans', 'Medium', NULL
FROM dr WHERE n >= 10 AND greatest(fpd, cancelled) * 100.0 / n > {{dealer_alert_pct}}
