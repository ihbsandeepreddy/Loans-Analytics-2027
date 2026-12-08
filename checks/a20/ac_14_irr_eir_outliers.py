"""AC-14 IRR / EIR Outliers.

On the latest EIR Schedule tape, by product: EIR below the contractual ROI, EIR above the
product's maximum ROI plus max_eir_spread_pct (fees and subvention lift EIR above ROI,
not by that much), and EIR more than sd_threshold standard deviations from the product
mean. Leads for the auditor; the EI group recomputes EIR.
"""

REQUIRES = ["eir_schedule", "loan_master"]
PARAMS = {"below_roi_tolerance_pct": 0.01, "max_eir_spread_pct": 10}


def run(ctx):
    return """
    WITH e AS (
      SELECT e.lan, coalesce(e.as_on_date, e._tape_date) AS tape, e.eir_pct, l.roi_pct,
             l.product_code, e._row_no
      FROM silver_eir_schedule e JOIN v_loan l USING (lan)),
    last AS (SELECT * FROM e WHERE tape = (SELECT max(tape) FROM e)),
    s AS (SELECT product_code, avg(eir_pct) AS mu, stddev_samp(eir_pct) AS sd FROM last GROUP BY 1)
    SELECT l.lan AS entity_id, l.tape AS as_on_date, l.product_code, l.roi_pct AS expected,
           l.eir_pct AS actual, l.eir_pct - l.roi_pct AS difference, round(s.mu, 4) AS product_mean,
           round(s.sd, 4) AS product_sd, p.max_roi_pct,
           CASE WHEN l.eir_pct < l.roi_pct - {{below_roi_tolerance_pct}} THEN 'EIR below contractual ROI'
                WHEN l.eir_pct > p.max_roi_pct + {{max_eir_spread_pct}} THEN 'EIR above the product range'
                ELSE 'EIR beyond ' || {{sd_threshold}} || ' SD of the product mean' END AS reason,
           l._row_no AS source_row_no
    FROM last l JOIN s USING (product_code) LEFT JOIN silver_product_master_rate_grid p USING (product_code)
    WHERE l.eir_pct < l.roi_pct - {{below_roi_tolerance_pct}}
       OR l.eir_pct > p.max_roi_pct + {{max_eir_spread_pct}}
       OR abs(l.eir_pct - s.mu) > {{sd_threshold}} * s.sd
    """
