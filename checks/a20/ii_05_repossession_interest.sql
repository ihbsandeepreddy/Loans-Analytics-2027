-- II-05 Repossession Interest: after repossession, income is recognised only on receipt.
-- Flags Interest File accruals after the repossession date beyond interest collected, and
-- register income above the interest actually collected between repossession and sale
-- (when the sale falls inside the Collection Report window). How sale proceeds were
-- applied and the shortfall written off are reviewed on file (assisted).
-- Known limit: a repossession and sale both before the Collection Report window cannot be
-- tested from data (the register's income cannot be agreed to receipts); it is listed by
-- the register review, not flagged here.
-- requires: repossession_register
-- param tolerance_abs = 1
WITH win AS (SELECT min(receipt_date) AS lo, max(receipt_date) AS hi FROM silver_collection_report),
col AS (
  SELECT r.lan, sum(c.interest_allocated) AS interest_collected
  FROM silver_repossession_register r JOIN silver_collection_report c
    ON c.lan = r.lan AND c.receipt_date >= r.repossession_date AND c.receipt_date <= coalesce(r.closure_date, r.sale_date)
  GROUP BY r.lan)
SELECT r.lan AS entity_id, NULL::DATE AS as_on_date, coalesce(c.interest_collected, 0) AS expected,
       r.interest_income AS actual, r.interest_income - coalesce(c.interest_collected, 0) AS difference,
       r.interest_income AS amount_at_risk, 'register income above interest collected after repossession' AS reason,
       r._row_no AS source_row_no
FROM silver_repossession_register r LEFT JOIN col c USING (lan), win
WHERE r.repossession_date >= win.lo AND coalesce(r.closure_date, r.sale_date) <= win.hi
  AND r.interest_income > coalesce(c.interest_collected, 0) + {{tolerance_abs}}
UNION ALL
SELECT i.lan, i.tape, i.interest_collected, i.interest_income, i.interest_income - i.interest_collected,
       i.interest_income, 'interest accrued after repossession', i._row_no
FROM v_int i JOIN silver_repossession_register r USING (lan)
WHERE i.tape > r.repossession_date AND i.interest_income > i.interest_collected + {{tolerance_abs}}
