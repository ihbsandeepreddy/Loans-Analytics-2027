"""FN-03 Beneficiary Name Match.

The beneficiary name on each disbursement is compared (Jaro-Winkler, inside the query) with
the borrower's name for direct loans, and with the dealer's usual beneficiary name for
dealer-paid loans. Scores below name_similarity_min are listed; a beneficiary account that
belongs to an employee (HR Master, compared as tokens) is High.
"""

from lekha.checks.raw import bronze_sql

REQUIRES = ["disbursement_report", "customer_master"]
PARAMS = {"name_similarity_min": 0.8}


def run(ctx):
    raw = bronze_sql(ctx, "customer_master", ["customer_name"], keys=["customer_id"])
    try:
        ctx.query("SELECT bank_account_no FROM silver_hr_master LIMIT 1")
        hr = "SELECT DISTINCT bank_account_no FROM silver_hr_master WHERE bank_account_no IS NOT NULL"
    except Exception:  # noqa: BLE001 - HR Master is optional
        hr = "SELECT CAST(NULL AS VARCHAR) AS bank_account_no WHERE false"
    return f"""
    WITH n AS (SELECT customer_id, any_value(customer_name) AS nm FROM ({raw}) GROUP BY 1),
    d AS (SELECT * FROM silver_disbursement_report),
    usual AS (
      SELECT dealer_code, mode(upper(trim(beneficiary_name))) AS dealer_name FROM d
      WHERE coalesce(dealer_code, 'DIRECT') <> 'DIRECT' GROUP BY 1),
    emp AS ({hr}),
    x AS (
      SELECT d.lan, d.customer_id, d.dealer_code, d.disbursed_amount, d._row_no, d._load_id,
             d.bank_account_no IN (SELECT bank_account_no FROM emp) AS employee_account,
             CASE WHEN coalesce(d.dealer_code, 'DIRECT') = 'DIRECT'
                  THEN jaro_winkler_similarity(upper(trim(d.beneficiary_name)), upper(trim(n.nm)))
                  ELSE greatest(jaro_winkler_similarity(upper(trim(d.beneficiary_name)), u.dealer_name),
                                jaro_winkler_similarity(upper(trim(d.beneficiary_name)), upper(trim(n.nm)))) END AS score
      FROM d LEFT JOIN n ON n.customer_id = d.customer_id LEFT JOIN usual u ON u.dealer_code = d.dealer_code
      WHERE d.beneficiary_name IS NOT NULL)
    SELECT lan AS entity_id, 'lan' AS entity_type, customer_id, dealer_code, round(score, 3) AS name_similarity,
           employee_account, disbursed_amount AS amount_at_risk,
           CASE WHEN employee_account THEN 'disbursed to an employee''s bank account'
                ELSE 'beneficiary name does not match the borrower or the dealer' END AS reason,
           CASE WHEN employee_account OR score < 0.6 THEN 'High' ELSE 'Medium' END AS severity,
           _row_no AS source_row_no, _load_id AS source_load_id
    FROM x WHERE employee_account OR coalesce(score, 0) < {{{{name_similarity_min}}}}
    """
