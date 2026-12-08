-- DL-06 Impossible Dates: sanction or disbursement after the report date, before the
-- product launch date, or before the minimum valid date.
-- requires: loan_master
WITH l AS (
  SELECT l.*, coalesce(CAST({{product_launch_date}} AS DATE), p.product_launch_date) AS launch
  FROM v_loan l LEFT JOIN silver_product_master_rate_grid p USING (product_code))
SELECT lan AS entity_id, sanction_date, disbursement_date, launch AS product_launch_date,
       concat_ws('; ',
         CASE WHEN greatest(sanction_date, disbursement_date) > {{period_end}} THEN 'dated after the report date' END,
         CASE WHEN least(sanction_date, disbursement_date) < launch THEN 'dated before product launch' END,
         CASE WHEN least(sanction_date, disbursement_date) < CAST({{min_valid_date}} AS DATE)
              THEN 'dated before ' || {{min_valid_date}} END) AS reason,
       _row_no AS source_row_no
FROM l
WHERE greatest(sanction_date, disbursement_date) > {{period_end}}
   OR least(sanction_date, disbursement_date) < launch
   OR least(sanction_date, disbursement_date) < CAST({{min_valid_date}} AS DATE)
