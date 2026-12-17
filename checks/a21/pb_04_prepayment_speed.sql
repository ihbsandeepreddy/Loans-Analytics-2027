-- PB-04 Prepayment Speed: monthly SMM = principal prepaid (fall in principal beyond the
-- scheduled principal, plus foreclosures) / (opening principal - scheduled principal); CPR =
-- 1 - (1 - SMM)^12, by product, for the working paper and for the EIR and ALM behavioural
-- assumptions (Low). Products whose CPR exceeds cpr_alert_pct are Medium: EIR schedules that
-- assume no prepayment overstate the amortisation period.
-- requires: ead, repayment_schedule
-- param cpr_alert_pct = 25
WITH sched AS (
  SELECT lan, last_day(due_date) AS tape, sum(principal_due) AS sch FROM silver_repayment_schedule GROUP BY ALL),
t AS (SELECT tape, prev_tape FROM v_tapes WHERE prev_tape IS NOT NULL),
f AS (SELECT lan, last_day(closure_date) AS tape, outstanding_at_closure FROM silver_closed_loan_list WHERE upper(closure_type) LIKE 'FORECLOS%'),
x AS (
  SELECT a.product_code, t.tape, a.outstanding_principal AS open, coalesce(s.sch, 0) AS sch,
         CASE WHEN n.lan IS NOT NULL THEN greatest(a.outstanding_principal - coalesce(s.sch, 0) - n.outstanding_principal, 0)
              ELSE coalesce(fc.outstanding_at_closure, 0) END AS prepaid
  FROM t JOIN v_ead a ON a.tape = t.prev_tape
  LEFT JOIN v_ead n ON n.lan = a.lan AND n.tape = t.tape
  LEFT JOIN sched s ON s.lan = a.lan AND s.tape = t.tape
  LEFT JOIN f fc ON fc.lan = a.lan AND fc.tape = t.tape
  WHERE NOT coalesce(a.npa_flag, false)),
p AS (SELECT product_code, sum(prepaid) / nullif(sum(open - sch), 0) / count(DISTINCT tape) AS smm, sum(prepaid) AS prepaid,
             sum(open) / count(DISTINCT tape) AS avg_pos FROM x GROUP BY 1)
SELECT product_code AS entity_id, 'segment' AS entity_type, round(smm * 100, 3) AS smm_pct,
       {{cpr_alert_pct}} AS expected, round((1 - power(1 - smm, 12)) * 100, 2) AS actual, prepaid AS prepaid_principal,
       avg_pos AS amount_at_risk,
       CASE WHEN (1 - power(1 - smm, 12)) * 100 > {{cpr_alert_pct}} THEN 'prepayment speed high: check the EIR and ALM behavioural assumptions'
            ELSE 'prepayment speed (CPR) for the product: compare with the EIR and ALM assumptions' END AS reason,
       CASE WHEN (1 - power(1 - smm, 12)) * 100 > {{cpr_alert_pct}} THEN 'Medium' ELSE 'Low' END AS severity
FROM p WHERE smm IS NOT NULL
