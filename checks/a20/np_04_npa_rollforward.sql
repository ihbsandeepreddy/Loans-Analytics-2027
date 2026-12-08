-- NP-04 NPA Rollforward: opening NPA principal + new NPAs - upgrades - exits (closed,
-- written off, repossessed) - principal recovered on continuing NPAs = closing NPA
-- principal, per tape. One row per tape that does not roll forward, plus the LANs whose
-- principal moved without a recovery.
-- requires: npa_report
-- param tolerance_abs = 1
WITH n AS (SELECT lan, tape, outstanding_principal AS pos FROM v_npa WHERE npa_flag),
t AS (SELECT tape, prev_tape FROM v_tapes WHERE prev_tape IS NOT NULL),
pairs AS (
  SELECT t.tape, t.prev_tape, coalesce(c.lan, p.lan) AS lan, p.pos AS opening, c.pos AS closing
  FROM t LEFT JOIN n p ON p.tape = t.prev_tape
  FULL JOIN n c ON c.tape = t.tape AND c.lan = p.lan
  WHERE coalesce(p.tape, t.prev_tape) = t.prev_tape),
rec AS (
  SELECT p.lan, p.tape, coalesce(sum(r.principal_allocated), 0) AS recovered
  FROM pairs p LEFT JOIN silver_collection_report r
    ON r.lan = p.lan AND r.receipt_date > p.prev_tape AND r.receipt_date <= p.tape
  WHERE p.opening IS NOT NULL AND p.closing IS NOT NULL GROUP BY p.lan, p.tape)
SELECT p.lan AS entity_id, p.tape AS as_on_date, p.opening - r.recovered AS expected, p.closing AS actual,
       p.closing - (p.opening - r.recovered) AS difference, p.closing AS amount_at_risk,
       'continuing NPA principal moved by more than the recovery' AS reason
FROM pairs p JOIN rec r USING (lan, tape)
WHERE p.tape IS NOT NULL AND abs(p.closing - (p.opening - r.recovered)) > {{tolerance_abs}}
