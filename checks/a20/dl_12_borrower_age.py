"""DL-12 Borrower Age.

Age at disbursement below the minimum (18, or the product minimum) and age at maturity
above the product maximum. The date of birth is tokenised in Silver, so the age is
computed from the raw value in Bronze; only the LAN and the ages leave the query.
"""

from lekha.checks.raw import bronze_sql

REQUIRES = ["customer_master", "loan_master"]


def run(ctx):
    raw = bronze_sql(ctx, "customer_master", ["birth_date"], keys=["customer_id"])
    return f"""
    WITH dob AS (SELECT customer_id, min(birth_date) AS birth_date FROM ({raw}) GROUP BY 1),
    l AS (
      SELECT l.lan, l.customer_id, l.disbursement_date, l.maturity_date,
             coalesce(p.min_age_years, {{{{min_age_years}}}}) AS min_age,
             coalesce({{{{max_age_at_maturity_years}}}}, p.max_age_at_maturity_years) AS max_age,
             date_diff('day', d.birth_date, l.disbursement_date) / 365.25 AS age_at_disbursement,
             date_diff('day', d.birth_date, l.maturity_date) / 365.25 AS age_at_maturity
      FROM v_loan l JOIN dob d USING (customer_id)
      LEFT JOIN silver_product_master_rate_grid p USING (product_code))
    SELECT lan AS entity_id, customer_id, round(age_at_disbursement, 1) AS age_at_disbursement,
           round(age_at_maturity, 1) AS age_at_maturity, min_age, max_age,
           CASE WHEN age_at_disbursement < min_age THEN 'below minimum age at disbursement'
                ELSE 'above maximum age at maturity' END AS reason
    FROM l
    WHERE age_at_disbursement < min_age OR age_at_maturity > max_age
    """
