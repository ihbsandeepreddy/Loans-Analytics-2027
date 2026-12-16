-- PB-02 Roll-rate Matrix: principal moving between DPD buckets from one tape to the next
-- (Current, 1-30, 31-60, 61-90, 91-180, 180+, Written off, Closed). The average forward-roll
-- and cure rate of each bucket is listed (Low) for comparison with the ECL model; a cure rate
-- in a quarter-end month above window_dressing_multiple x the bucket's average in other months
-- is flagged as possible window dressing.
-- requires: ead
-- param window_dressing_multiple = 1.5
WITH b AS (
  SELECT lan, tape, outstanding_principal AS pos,
         CASE WHEN dpd <= 0 THEN 0 WHEN dpd <= 30 THEN 1 WHEN dpd <= 60 THEN 2 WHEN dpd <= 90 THEN 3 WHEN dpd <= 180 THEN 4 ELSE 5 END AS k
  FROM v_ead),
wo AS (SELECT DISTINCT lan, last_day(write_off_date) AS m FROM silver_write_off_register),
t AS (SELECT tape, prev_tape FROM v_tapes WHERE prev_tape IS NOT NULL),
mv AS (
  SELECT t.tape, a.k AS k0, coalesce(n.k, CASE WHEN w.lan IS NOT NULL THEN 6 ELSE 7 END) AS k1, a.pos
  FROM t JOIN b a ON a.tape = t.prev_tape LEFT JOIN b n ON n.lan = a.lan AND n.tape = t.tape
  LEFT JOIN wo w ON w.lan = a.lan AND w.m <= t.tape),
r AS (
  SELECT tape, k0, sum(pos) AS pos, sum(pos) FILTER (WHERE k1 BETWEEN k0 + 1 AND 6) AS fwd,
         sum(pos) FILTER (WHERE k1 < k0) AS cure
  FROM mv WHERE k0 > 0 GROUP BY ALL),
nm AS (SELECT * FROM (VALUES (1, '1-30'), (2, '31-60'), (3, '61-90'), (4, '91-180'), (5, '180+')) v(k0, bucket)),
avg_r AS (
  SELECT k0, sum(coalesce(fwd, 0)) * 100 / sum(pos) AS fwd_pct, sum(coalesce(cure, 0)) * 100 / sum(pos) AS cure_pct,
         sum(coalesce(cure, 0)) FILTER (WHERE month(tape) NOT IN (3, 6, 9, 12)) * 100
           / nullif(sum(pos) FILTER (WHERE month(tape) NOT IN (3, 6, 9, 12)), 0) AS cure_other
  FROM r GROUP BY 1)
SELECT 'Bucket ' || nm.bucket AS entity_id, 'segment' AS entity_type, NULL AS as_on_date, NULL AS expected,
       round(a.fwd_pct, 2) AS actual, round(a.cure_pct, 2) AS cure_rate_pct, round(a.fwd_pct, 2) AS forward_roll_pct,
       NULL AS amount_at_risk, 'average monthly roll rates: compare with the transition assumptions in the ECL model' AS reason, 'Low' AS severity
FROM avg_r a JOIN nm USING (k0)
UNION ALL
SELECT 'Bucket ' || nm.bucket || '|' || strftime(r.tape, '%Y-%m'), 'segment', r.tape, round(a.cure_other, 2),
       round(r.cure * 100 / r.pos, 2), round(r.cure * 100 / r.pos, 2), NULL, r.cure,
       'cure rate at quarter-end well above other months: check receipts after the period for reversals', 'High'
FROM r JOIN avg_r a USING (k0) JOIN nm USING (k0)
WHERE month(r.tape) IN (3, 6, 9, 12) AND r.pos > 0 AND a.cure_other > 0
  AND r.cure * 100 / r.pos > {{window_dressing_multiple}} * a.cure_other
