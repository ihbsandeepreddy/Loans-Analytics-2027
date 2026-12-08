-- AC-01 Sanction vs Disbursed: disbursed above sanction (High); and for every loan,
-- sanction - (processing fee + insurance + other charges + advance EMI + subvention) must
-- equal the net amount disbursed within the tolerance. Lists the unexplained difference.
-- requires: loan_master
-- param tolerance_abs = 1
WITH l AS (
  SELECT *, sanction_amount - coalesce(processing_fee, 0) - coalesce(insurance_amount, 0)
            - coalesce(other_charges, 0) - coalesce(advance_emi_deducted, 0)
            - coalesce(subvention_amount, 0) AS expected_net
  FROM v_loan)
SELECT lan AS entity_id, sanction_amount, disbursed_amount, expected_net AS expected,
       net_disbursed_amount AS actual, net_disbursed_amount - expected_net AS difference,
       disbursed_amount AS amount_at_risk,
       CASE WHEN disbursed_amount > sanction_amount + {{tolerance_abs}} THEN 'disbursed above sanction'
            ELSE 'net disbursal not explained by deductions' END AS reason,
       CASE WHEN disbursed_amount > sanction_amount + {{tolerance_abs}} THEN 'High' ELSE 'Medium' END AS severity,
       _row_no AS source_row_no
FROM l
WHERE disbursed_amount > sanction_amount + {{tolerance_abs}}
   OR abs(expected_net - net_disbursed_amount) > {{tolerance_abs}}
