"""BR-03 Related Parties.

Borrowers whose PAN matches the related-party list (compared as tokens) are High. Borrower
names that match a related party or an employee are Medium: names are tokenised in Silver,
so the comparison reads the raw name from Bronze inside the query, and only the customer ID
and the matched relationship leave it.
"""

from lekha.checks.raw import bronze_sql

REQUIRES = ["customer_master", "related_party_list"]


def run(ctx):
    raw = bronze_sql(ctx, "customer_master", ["customer_name"], keys=["customer_id"])
    hr = "SELECT party_name, 'Employee' AS relationship FROM silver_hr_master"
    try:
        ctx.query("SELECT 1 FROM silver_hr_master LIMIT 1")
    except Exception:  # noqa: BLE001 - HR Master is optional here
        hr = "SELECT CAST(NULL AS VARCHAR) AS party_name, CAST(NULL AS VARCHAR) AS relationship WHERE false"
    return f"""
    WITH names AS ({raw}),
    parties AS (SELECT party_name, relationship FROM silver_related_party_list UNION ALL {hr}),
    pan AS (
      SELECT c.customer_id, r.relationship, 'PAN' AS matched_on
      FROM v_customer c JOIN silver_related_party_list r ON r.pan = c.pan
      WHERE c.pan IS NOT NULL),
    nm AS (
      SELECT DISTINCT n.customer_id, p.relationship, 'name' AS matched_on
      FROM names n JOIN parties p
        ON upper(trim(regexp_replace(n.customer_name, '\\s+', ' ', 'g')))
         = upper(trim(regexp_replace(p.party_name, '\\s+', ' ', 'g')))
      WHERE n.customer_id NOT IN (SELECT customer_id FROM pan))
    SELECT customer_id AS entity_id, 'customer' AS entity_type, relationship, matched_on,
           'borrower matches a related party' AS reason,
           CASE WHEN matched_on = 'PAN' THEN 'High' ELSE 'Medium' END AS severity
    FROM (SELECT * FROM pan UNION ALL SELECT * FROM nm)
    """
