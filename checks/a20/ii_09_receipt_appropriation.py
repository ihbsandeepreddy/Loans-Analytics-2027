"""II-09 Receipt Appropriation.

Re-apply each receipt in the policy order (charges, then interest, then principal). The
charges due on a receipt are the bounce charges it clears (bounce_count x rate), any
foreclosure charge and penal charges; a receipt that put money to principal while leaving
those charges unpaid is flagged. Interest-before-principal is checked by NP-01's DPD
rebuild.
"""

REQUIRES = ["collection_report"]
PARAMS = {"bounce_charge_rate": 500.0, "tolerance_abs": 1.0}


def run(ctx):
    return """
    WITH c AS (
      SELECT *, coalesce(bounce_count, 0) * coalesce(bounce_charge_rate, {{bounce_charge_rate}})
                + coalesce(foreclosure_charge_amount, 0) + coalesce(penal_charge_amount, 0) AS charges_due
      FROM silver_collection_report)
    SELECT receipt_no AS entity_id, 'receipt' AS entity_type, lan, receipt_date,
           least(charges_due, receipt_amount) AS expected, charges_allocated AS actual,
           charges_allocated - least(charges_due, receipt_amount) AS difference,
           principal_allocated, interest_allocated, receipt_amount AS amount_at_risk,
           'principal credited before charges due' AS reason, _row_no AS source_row_no
    FROM c
    WHERE charges_allocated < least(charges_due, receipt_amount) - {{tolerance_abs}}
      AND principal_allocated > 0
    """
