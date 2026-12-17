-- IP-04 Time-of-entry Analysis: journals entered on a Sunday or a national holiday (High when
-- the entry is also dated after its value date, i.e. back-dated). Transaction types in
-- system_types (posted automatically, such as NACH receipts) are left out unless back-dated.
-- Also makers posting more
-- than bulk_multiple x their usual daily volume in the last bulk_days days of a month.
-- requires: gl_journals_transaction_log, holiday_calendar
-- param bulk_days = 2
-- param bulk_multiple = 3
-- param system_types = ['RECEIPT', 'INTEREST_ACCRUAL']
WITH j AS (SELECT * FROM silver_gl_journals_transaction_log),
hol AS (SELECT holiday_date, any_value(holiday_name) AS holiday_name FROM silver_holiday_calendar
        WHERE state IS NULL OR upper(state) IN ('ALL', 'NATIONAL') GROUP BY 1),
nw AS (
  SELECT j.voucher_no, j.entry_date, j.value_date, j.maker_id, j.transaction_type, j.transaction_amount, j._row_no,
         coalesce(h.holiday_name, CASE WHEN dayofweek(j.entry_date) = 0 THEN 'Sunday' END) AS day_off
  FROM j LEFT JOIN hol h ON h.holiday_date = j.entry_date::DATE
  WHERE (dayofweek(j.entry_date) = 0 OR h.holiday_date IS NOT NULL)
    AND (NOT list_contains({{system_types}}, upper(coalesce(j.transaction_type, ''))) OR j.entry_date::DATE > j.value_date)),
d AS (SELECT maker_id, entry_date::DATE AS d, count(*) AS n, sum(transaction_amount) AS amt FROM j GROUP BY ALL),
u AS (SELECT maker_id, median(n) AS usual FROM d GROUP BY 1),
b AS (SELECT d.*, u.usual FROM d JOIN u USING (maker_id) WHERE d.d > last_day(d.d) - {{bulk_days}} AND d.n > {{bulk_multiple}} * u.usual AND d.n >= 5)
SELECT voucher_no AS entity_id, 'transaction' AS entity_type, voucher_no, maker_id, transaction_type, entry_date, value_date,
       transaction_amount AS amount_at_risk,
       'entered on a ' || day_off || CASE WHEN entry_date::DATE > value_date THEN ', back-dated to ' || value_date ELSE '' END AS reason,
       CASE WHEN entry_date::DATE > value_date THEN 'High' ELSE 'Low' END AS severity, _row_no AS source_row_no
FROM nw
UNION ALL
SELECT maker_id || '|' || strftime(d, '%Y-%m-%d'), 'user', NULL, maker_id, NULL, d, NULL, amt,
       n || ' entries at month-end against a usual ' || usual || ' a day', 'Medium', NULL
FROM b
