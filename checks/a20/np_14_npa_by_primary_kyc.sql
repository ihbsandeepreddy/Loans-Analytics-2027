-- NP-14 NPA by Primary KYC: group loans by the primary borrower's KYC (PAN token, else
-- CKYC number, else Customer ID). If any loan of the borrower is NPA at a tape, every
-- other loan must be NPA (IRACP). Catches one person under two Customer IDs.
-- requires: ead, customer_master
WITH k AS (SELECT customer_id, coalesce(pan, ckyc_no, customer_id) AS kyc FROM v_customer),
e AS (SELECT e.*, coalesce(k.kyc, e.customer_id) AS kyc FROM v_ead e LEFT JOIN k USING (customer_id)),
g AS (SELECT tape, kyc, bool_or(npa_flag) AS any_npa FROM e GROUP BY ALL)
SELECT e.lan AS entity_id, e.tape AS as_on_date, e.customer_id, e.dpd,
       e.outstanding_principal AS amount_at_risk, 'borrower (by KYC) has an NPA loan, this loan is standard' AS reason,
       e._row_no AS source_row_no
FROM e JOIN g USING (tape, kyc)
WHERE g.any_npa AND NOT coalesce(e.npa_flag, FALSE)
