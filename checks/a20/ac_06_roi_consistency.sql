-- AC-06 ROI Consistency: the ROI in the EAD and the Interest File must equal the Loan
-- Master ROI, and the Loan Master ROI must sit inside the product rate grid.
-- requires: loan_master
SELECT l.lan AS entity_id, NULL::DATE AS as_on_date, 'loan_master' AS source_report,
       p.min_roi_pct || ' - ' || p.max_roi_pct AS expected, l.roi_pct AS actual,
       'ROI outside the product grid' AS reason, l._row_no AS source_row_no
FROM v_loan l JOIN silver_product_master_rate_grid p USING (product_code)
WHERE l.roi_pct < p.min_roi_pct OR l.roi_pct > p.max_roi_pct
UNION ALL
SELECT x.lan, x.tape, x.src, CAST(l.roi_pct AS VARCHAR), CAST(x.roi_pct AS VARCHAR),
       'ROI in ' || x.src || ' differs from Loan Master', x._row_no
FROM (SELECT lan, tape, roi_pct, 'ead' AS src, _row_no FROM v_ead
      UNION ALL SELECT lan, tape, roi_pct, 'interest_file', _row_no FROM v_int) x
JOIN v_loan l USING (lan)
WHERE x.roi_pct IS NOT NULL AND abs(x.roi_pct - l.roi_pct) > {{roi_tolerance_pct}} + 0.0001
