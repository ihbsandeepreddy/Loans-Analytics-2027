"""DCI-06 Format Validity.

LAN length / prefix, PAN, mobile and PIN patterns, and default dates (1900, 1970, 9999).
PAN and mobile are tokenised in Silver, so their format is tested on the raw value in
Bronze; only the customer ID and the field name leave the query.
"""

from lekha.checks.raw import bronze_sql

REQUIRES = ["loan_master", "customer_master"]
PARAMS = {
    "lan_pattern": "^[A-Z]{2,3}[0-9]{10}$",
    "pan_pattern": "^[A-Z]{5}[0-9]{4}[A-Z]$",
    "mobile_pattern": "^[6-9][0-9]{9}$",
    "pin_pattern": "^[1-9][0-9]{5}$",
}


def run(ctx):
    raw = bronze_sql(ctx, "customer_master", ["pan", "mobile_no"], keys=["customer_id"])
    return f"""
    WITH lm AS (SELECT * FROM silver_loan_master),
    dd AS (SELECT unnest(CAST({{{{default_dates}}}} AS DATE[])) AS d),
    cm_raw AS ({raw}),
    cm AS (SELECT c.customer_id, c.pin_code, c._row_no, c._load_id, r.pan, r.mobile_no
           FROM silver_customer_master c
           LEFT JOIN cm_raw r ON r.customer_id = c.customer_id AND r._row_no = c._row_no)
    SELECT lan AS entity_id, 'lan' AS entity_type, 'loan_master' AS source_report,
           'LAN format' AS field, _row_no AS source_row_no, _load_id AS source_load_id
    FROM lm WHERE lan IS NOT NULL AND NOT regexp_full_match(lan, {{{{lan_pattern}}}})
    UNION ALL
    SELECT lan, 'lan', 'loan_master', 'default date in ' || col, _row_no, _load_id
    FROM (UNPIVOT (SELECT lan, _row_no, _load_id, sanction_date, disbursement_date,
                          first_emi_date, maturity_date, application_date, interest_start_date
                   FROM lm)
          ON sanction_date, disbursement_date, first_emi_date, maturity_date,
             application_date, interest_start_date INTO NAME col VALUE v)
    WHERE v IN (SELECT d FROM dd)
    UNION ALL
    SELECT customer_id, 'customer', 'customer_master', 'PAN format', _row_no, _load_id
    FROM cm WHERE pan IS NOT NULL AND NOT regexp_full_match(upper(pan), {{{{pan_pattern}}}})
    UNION ALL
    SELECT customer_id, 'customer', 'customer_master', 'mobile format', _row_no, _load_id
    FROM cm WHERE mobile_no IS NOT NULL AND NOT regexp_full_match(
        right(regexp_replace(mobile_no, '[^0-9]', '', 'g'), 10), {{{{mobile_pattern}}}})
      OR (mobile_no IS NOT NULL AND length(regexp_replace(mobile_no, '[^0-9]', '', 'g')) < 10)
    UNION ALL
    SELECT customer_id, 'customer', 'customer_master', 'PIN code format', _row_no, _load_id
    FROM cm WHERE pin_code IS NOT NULL AND NOT regexp_full_match(pin_code, {{{{pin_pattern}}}})
    """
