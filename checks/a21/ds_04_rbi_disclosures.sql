-- DS-04 RBI Disclosures (Scale Based Regulation disclosures): concentration of advances and
-- of NPAs (top 20 borrowers) and sector (product) exposure with gross NPA %, recomputed at the
-- latest tape for agreement to the notes (Low). Restructured accounts are counted with their
-- balance.
-- requires: ead
WITH e AS (SELECT * FROM v_ead WHERE tape = {{as_on_date}}),
tot AS (SELECT sum(outstanding_principal) AS pos, sum(outstanding_principal) FILTER (WHERE npa_flag) AS npa FROM e),
b AS (
  SELECT customer_id, sum(outstanding_principal) AS pos, sum(outstanding_principal) FILTER (WHERE npa_flag) AS npa FROM e GROUP BY 1),
top_adv AS (SELECT sum(pos) AS v FROM (SELECT pos FROM b ORDER BY pos DESC LIMIT 20)),
top_npa AS (SELECT sum(npa) AS v FROM (SELECT npa FROM b WHERE npa > 0 ORDER BY npa DESC LIMIT 20)),
sec AS (
  SELECT product_code, sum(outstanding_principal) AS pos, sum(outstanding_principal) FILTER (WHERE npa_flag) AS npa FROM e GROUP BY 1)
SELECT 'Top 20 borrowers: advances' AS entity_id, 'portfolio' AS entity_type, top_adv.v AS actual,
       round(top_adv.v * 100 / tot.pos, 2) AS pct_of_total, top_adv.v AS amount_at_risk,
       'concentration of advances recomputed: agree to the RBI disclosure' AS reason, 'Low' AS severity
FROM top_adv, tot
UNION ALL
SELECT 'Top 20 borrowers: NPAs', 'portfolio', top_npa.v, round(top_npa.v * 100 / nullif(tot.npa, 0), 2), top_npa.v,
       'concentration of NPAs recomputed: agree to the RBI disclosure', 'Low' FROM top_npa, tot
UNION ALL
SELECT 'Sector ' || product_code, 'portfolio', pos, round(coalesce(npa, 0) * 100 / pos, 2), pos,
       'sector exposure and gross NPA % recomputed: agree to the RBI disclosure', 'Low' FROM sec
UNION ALL
SELECT 'Restructured accounts', 'portfolio', sum(outstanding_principal), count(*), sum(outstanding_principal),
       'restructured accounts recomputed: agree to the RBI disclosure', 'Low'
FROM e WHERE coalesce(restructure_flag, false) HAVING count(*) > 0
