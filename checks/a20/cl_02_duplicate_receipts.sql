-- CL-02 Duplicate Receipts: the same LAN, date and amount on more than one receipt, or one
-- UTR on more than one receipt. Every receipt in a duplicate set is listed.
-- requires: collection_report
WITH c AS (SELECT * FROM silver_collection_report WHERE coalesce(receipt_status, 'CLEARED') <> 'REVERSED'),
k AS (SELECT lan, receipt_date, receipt_amount FROM c GROUP BY ALL HAVING count(*) > 1),
u AS (SELECT utr_no FROM c WHERE utr_no IS NOT NULL GROUP BY ALL HAVING count(*) > 1)
SELECT c.receipt_no AS entity_id, 'receipt' AS entity_type, c.lan, c.receipt_date, c.utr_no,
       c.receipt_amount AS amount_at_risk,
       concat_ws('; ', CASE WHEN k.lan IS NOT NULL THEN 'same LAN, date and amount' END,
                       CASE WHEN u.utr_no IS NOT NULL THEN 'UTR used more than once' END) AS reason,
       'High' AS severity, c._row_no AS source_row_no, c._load_id AS source_load_id
FROM c
LEFT JOIN k ON k.lan = c.lan AND k.receipt_date = c.receipt_date AND k.receipt_amount = c.receipt_amount
LEFT JOIN u ON u.utr_no = c.utr_no
WHERE k.lan IS NOT NULL OR u.utr_no IS NOT NULL
