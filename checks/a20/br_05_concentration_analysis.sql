-- BR-05 Concentration Analysis: the top_n_borrowers by principal outstanding at the latest
-- tape, and branches, dealers and states holding segment_share_pct or more of the book.
-- A listing for comparison with internal limits and exposure norms.
-- requires: ead
-- param segment_share_pct = 10
WITH e AS (
  SELECT e.lan, e.customer_id, e.branch_code, e.outstanding_principal, l.dealer_code, c.state
  FROM v_ead e LEFT JOIN v_loan l USING (lan) LEFT JOIN v_customer c ON c.customer_id = e.customer_id
  WHERE e.tape = {{as_on_date}} AND coalesce(e.outstanding_principal, 0) > 0),
tot AS (SELECT sum(outstanding_principal) AS t FROM e),
seg AS (
  SELECT * FROM (
    SELECT 'borrower' AS dimension, customer_id AS segment, sum(outstanding_principal) AS pos, count(*) AS loans
    FROM e GROUP BY customer_id ORDER BY pos DESC, segment LIMIT CAST({{top_n_borrowers}} AS INTEGER))
  UNION ALL SELECT 'branch', branch_code, sum(outstanding_principal), count(*) FROM e GROUP BY ALL
  UNION ALL SELECT 'dealer', dealer_code, sum(outstanding_principal), count(*) FROM e GROUP BY ALL
  UNION ALL SELECT 'state', state, sum(outstanding_principal), count(*) FROM e GROUP BY ALL)
SELECT dimension || '|' || coalesce(segment, '(blank)') AS entity_id, 'segment' AS entity_type, dimension, segment,
       loans, pos AS amount_at_risk, round(pos / t * 100, 2) AS share_pct, {{as_on_date}} AS as_on_date,
       CASE WHEN dimension = 'borrower' THEN 'top borrower' ELSE 'segment above share threshold' END AS reason,
       'Low' AS severity
FROM seg, tot
WHERE dimension = 'borrower' OR pos / t * 100 >= {{segment_share_pct}}
