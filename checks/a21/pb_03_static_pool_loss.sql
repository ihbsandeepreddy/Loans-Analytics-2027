-- PB-03 Static Pool Loss: per product vintage (disbursement quarter), cumulative gross loss
-- (written off + principal now over 90 DPD) and net loss after recoveries as % of the amount
-- disbursed, with the ECL now held on the vintage as % of its principal. Every vintage with a
-- loss is listed for the working paper (Low); a vintage of min_vintage_loans or more whose
-- gross loss % exceeds loss_multiple x the product's average is Medium, to compare with the
-- lifetime ECL of the same vintages.
-- requires: ead, loan_master
-- param min_vintage_loans = 10
-- param loss_multiple = 2
WITH l AS (SELECT lan, product_code, strftime(disbursement_date, '%Y') || '-Q' || quarter(disbursement_date) AS vintage,
                  disbursed_amount FROM v_loan WHERE disbursed_amount > 0),
w AS (SELECT lan, sum(write_off_amount) AS wo, sum(coalesce(recovery_amount, 0)) AS rec FROM silver_write_off_register GROUP BY 1),
e AS (SELECT lan, outstanding_principal, dpd, provision_amount FROM v_ead WHERE tape = {{as_on_date}}),
v AS (
  SELECT l.product_code, l.vintage, count(*) AS loans, sum(l.disbursed_amount) AS disbursed,
         sum(coalesce(w.wo, 0)) AS written_off, sum(coalesce(w.rec, 0)) AS recovered,
         sum(e.outstanding_principal) FILTER (WHERE e.dpd > 90) AS npa_pos, sum(coalesce(e.provision_amount, 0)) AS ecl,
         sum(e.outstanding_principal) AS pos
  FROM l LEFT JOIN w USING (lan) LEFT JOIN e USING (lan) GROUP BY ALL),
x AS (SELECT *, (written_off + coalesce(npa_pos, 0)) * 100 / disbursed AS gross_pct,
             (written_off + coalesce(npa_pos, 0) - recovered) * 100 / disbursed AS net_pct FROM v),
a AS (SELECT product_code, sum(written_off + coalesce(npa_pos, 0)) * 100 / sum(disbursed) AS avg_pct FROM v GROUP BY 1)
SELECT product_code || '|' || vintage AS entity_id, 'cohort' AS entity_type, loans, round(a.avg_pct, 2) AS expected,
       round(gross_pct, 2) AS actual, round(net_pct, 2) AS net_loss_pct, round(ecl * 100 / nullif(pos, 0), 2) AS ecl_cover_pct,
       disbursed AS amount_at_risk,
       CASE WHEN loans >= {{min_vintage_loans}} AND gross_pct > {{loss_multiple}} * a.avg_pct
            THEN 'vintage losing well above the product average: compare with its lifetime ECL'
            ELSE 'static pool loss for the vintage (working paper)' END AS reason,
       CASE WHEN loans >= {{min_vintage_loans}} AND gross_pct > {{loss_multiple}} * a.avg_pct THEN 'Medium' ELSE 'Low' END AS severity
FROM x JOIN a USING (product_code) WHERE gross_pct > 0
