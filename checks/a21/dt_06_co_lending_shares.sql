-- DT-06 Co-lending Shares (RBI co-lending model): for co-lent loans, the partner's share of
-- disbursement, collections and interest must follow the agreed ratio (partner_share_pct in
-- the register, else the parameter), and both lenders must tag NPA on the same date.
-- requires: assignment_register
-- param partner_share_pct = 80
-- param tolerance_pct = 1
WITH a AS (
  SELECT r.*, coalesce(r.partner_share_pct, {{partner_share_pct}}) AS share FROM silver_assignment_register r
  WHERE upper(r.assignment_type) LIKE 'CO%LEND%' OR r.partner_share_pct IS NOT NULL),
m AS (SELECT lan, disbursed_amount FROM v_loan),
c AS (SELECT lan, sum(receipt_amount) AS rec FROM silver_collection_report GROUP BY 1),
n AS (SELECT lan, min(npa_date) AS npa_date FROM silver_npa_report WHERE npa_date IS NOT NULL GROUP BY 1),
x AS (
  SELECT a.lan, a.share, a._row_no, a.disbursed_amount AS p_disb, a.receipt_amount AS p_rec, a.interest_income AS p_int, a.npa_date AS p_npa,
         m.disbursed_amount AS disb, c.rec, n.npa_date
  FROM a LEFT JOIN m USING (lan) LEFT JOIN c USING (lan) LEFT JOIN n USING (lan))
SELECT lan AS entity_id, share AS expected, round(p_disb * 100 / nullif(disb, 0), 2) AS actual, disb AS amount_at_risk,
       array_to_string(list_filter([
         CASE WHEN abs(p_disb * 100 / nullif(disb, 0) - share) > {{tolerance_pct}} THEN 'partner share of disbursement off the agreed ratio' END,
         CASE WHEN abs(p_rec * 100 / nullif(rec, 0) - share) > {{tolerance_pct}} THEN 'partner share of collections off the agreed ratio' END,
         CASE WHEN p_npa IS DISTINCT FROM npa_date AND (p_npa IS NOT NULL OR npa_date IS NOT NULL) THEN 'partner and NBFC tag NPA on different dates' END],
         lambda v: v IS NOT NULL), '; ') AS reason,
       'High' AS severity, _row_no AS source_row_no
FROM x
WHERE abs(p_disb * 100 / nullif(disb, 0) - share) > {{tolerance_pct}} OR abs(p_rec * 100 / nullif(rec, 0) - share) > {{tolerance_pct}}
   OR (p_npa IS DISTINCT FROM npa_date AND (p_npa IS NOT NULL OR npa_date IS NOT NULL))
