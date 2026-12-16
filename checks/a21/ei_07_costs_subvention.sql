-- EI-07 Costs and Subvention in EIR: loans with a processing fee, DSA commission or
-- subvention that have no EIR schedule were taken to income or expense upfront instead of
-- being amortised. The fee income amortised in the EIR schedules for the year to date is
-- agreed to the EIR fee income in the trial balance (GL 410200).
-- requires: loan_master, eir_schedule
-- param tolerance_abs = 1000
-- param fee_income_gl = '410200'
WITH s AS (SELECT DISTINCT lan FROM silver_eir_schedule),
m AS (
  SELECT lan, coalesce(processing_fee, 0) AS fee, coalesce(dsa_commission_amount, 0) AS dsa,
         coalesce(subvention_amount, 0) AS subv, _row_no FROM v_loan
  WHERE lan IN (SELECT lan FROM v_ead WHERE tape = {{as_on_date}})),
am AS (
  SELECT sum(eir_amortisation_amount) AS amort FROM silver_eir_schedule
  WHERE coalesce(as_on_date, _tape_date) BETWEEN {{period_start}} AND {{as_on_date}}),
tb AS (
  SELECT abs(sum(gl_balance)) AS gl FROM silver_gl_tb
  WHERE CAST(gl_code AS VARCHAR) = {{fee_income_gl}} AND coalesce(as_on_date, _tape_date) = {{as_on_date}})
SELECT lan AS entity_id, 'lan' AS entity_type, fee + subv - dsa AS expected, NULL AS actual, NULL AS difference,
       fee + dsa + subv AS amount_at_risk,
       'fees or costs on a loan with no EIR schedule: taken upfront instead of amortised' AS reason, 'Medium' AS severity,
       _row_no AS source_row_no
FROM m WHERE lan NOT IN (SELECT lan FROM s) AND fee + dsa + subv > {{tolerance_abs}} / 10
UNION ALL
SELECT 'EIR fee income', 'gl_account', am.amort, tb.gl, tb.gl - am.amort, abs(tb.gl - am.amort),
       'EIR fee income in the trial balance differs from the amortisation in the EIR schedules', 'High', NULL
FROM am, tb WHERE tb.gl IS NOT NULL AND abs(tb.gl - am.amort) > {{tolerance_abs}}
