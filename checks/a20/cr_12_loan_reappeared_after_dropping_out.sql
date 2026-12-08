-- CR-12 Loan Reappeared After Dropping Out: a LAN present in an earlier tape, absent from
-- a later one and back again after that. One exception per missing tape.
-- requires: ead
WITH t AS (SELECT tape, row_number() OVER (ORDER BY tape) AS k FROM (SELECT DISTINCT tape FROM v_ead)),
p AS (SELECT DISTINCT e.lan, t.k FROM v_ead e JOIN t USING (tape)),
r AS (SELECT lan, min(k) AS a, max(k) AS b FROM p GROUP BY lan)
SELECT r.lan AS entity_id, t.tape AS as_on_date,
       'missing from the ' || t.tape || ' tape, present before and after' AS reason
FROM r JOIN t ON t.k > r.a AND t.k < r.b
ANTI JOIN p ON p.lan = r.lan AND p.k = t.k
