-- DT-02 Excess Interest Spread: per pool, EIS = PV of (borrower ROI - investor yield -
-- servicing fee) on the investors' share of the outstanding principal over the remaining
-- life, with the principal running off evenly and a constant prepayment rate (cpr_pct),
-- discounted at the investor yield. Compared with the EIS receivable carried; a difference
-- above tolerance_pct of the recomputed amount is listed.
-- requires: assignment_register
-- param cpr_pct = 10
-- param tolerance_pct = 20
WITH a AS (
  SELECT r.pool_id, r.lan, r.outstanding_principal * (100 - coalesce(r.retained_pct, 0)) / 100 AS inv_pos, m.roi_pct,
         r.investor_yield_pct, coalesce(r.servicing_fee_pct, 0) AS fee, coalesce(r.eis_receivable_amount, 0) AS eis,
         greatest(m.tenure_months - mdiff(m.disbursement_date, r.assignment_date), 1) AS rem
  FROM silver_assignment_register r JOIN v_loan m USING (lan)),
p AS (
  SELECT pool_id, sum(inv_pos) AS pos, sum(eis) AS eis,
         sum(inv_pos * greatest(roi_pct - investor_yield_pct - fee, 0) / 1200
             * (rem + 1) / 2 / (1 + ({{cpr_pct}} / 100) * rem / 24) / power(1 + investor_yield_pct / 1200, rem / 2)) AS eis_calc
  FROM a GROUP BY 1)
SELECT pool_id AS entity_id, 'pool' AS entity_type, round(eis_calc, 2) AS expected, eis AS actual, round(eis - eis_calc, 2) AS difference,
       pos AS amount_at_risk,
       CASE WHEN eis = 0 THEN 'excess spread on the pool not recognised as an EIS receivable'
            ELSE 'EIS receivable differs from the recomputed PV of excess spread' END AS reason,
       'Medium' AS severity
FROM p WHERE abs(eis - eis_calc) > eis_calc * {{tolerance_pct}} / 100 AND eis_calc > 0
