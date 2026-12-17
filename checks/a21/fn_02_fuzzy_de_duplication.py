"""FN-02 Fuzzy De-duplication.

Pairs of customer IDs with the same date of birth and the same father's name or address
(compared as tokens) are candidates; their names are compared inside the query (Jaro-Winkler
similarity, read from Bronze so no name leaves the database). Pairs at or above
jaro_winkler_min are one person holding several customer IDs, which defeats exposure limits
and borrower-level NPA tagging. The newer ID of each pair is listed.
"""

from lekha.checks.raw import bronze_sql

REQUIRES = ["customer_master"]
PARAMS = {"jaro_winkler_min": 0.9}


def run(ctx):
    raw = bronze_sql(ctx, "customer_master", ["customer_name"], keys=["customer_id"])
    return f"""
    WITH n AS (SELECT customer_id, any_value(customer_name) AS nm FROM ({raw}) GROUP BY 1),
    c AS (SELECT customer_id, birth_date, father_name, address, pan, _row_no FROM v_customer),
    p AS (
      SELECT a.customer_id AS a_id, b.customer_id AS b_id, b._row_no,
             a.father_name = b.father_name AS same_father, a.address = b.address AS same_address,
             a.pan = b.pan AS same_pan
      FROM c a JOIN c b ON a.birth_date = b.birth_date AND a.customer_id < b.customer_id
       AND (a.father_name = b.father_name OR a.address = b.address))
    SELECT p.b_id AS entity_id, 'customer' AS entity_type, p.a_id AS duplicate_of,
           round(jaro_winkler_similarity(upper(na.nm), upper(nb.nm)), 3) AS name_similarity,
           p.same_father, p.same_address, p.same_pan,
           'same date of birth and father''s name or address, near-identical name: one person with several customer IDs' AS reason,
           CASE WHEN coalesce(p.same_pan, false) THEN 'Medium' ELSE 'High' END AS severity,
           p._row_no AS source_row_no
    FROM p JOIN n na ON na.customer_id = p.a_id JOIN n nb ON nb.customer_id = p.b_id
    WHERE jaro_winkler_similarity(upper(na.nm), upper(nb.nm)) >= {{{{jaro_winkler_min}}}}
    """
