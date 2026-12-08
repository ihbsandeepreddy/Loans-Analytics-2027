-- DL-15 Matured but Still On-Book: loans past maturity with outstanding in the latest
-- tape, and how many consecutive tapes they have shown as matured. Confirm overdue
-- classification (NP-02) and no post-maturity interest (II-06).
-- requires: ead, loan_master
WITH m AS (
  SELECT e.lan, e.tape, e.outstanding_principal, e.dpd, e.npa_flag, l.maturity_date
  FROM v_ead e JOIN v_loan l USING (lan)
  WHERE l.maturity_date < e.tape AND e.outstanding_principal > 0)
SELECT lan AS entity_id, tape AS as_on_date, maturity_date, outstanding_principal AS amount_at_risk,
       dpd, npa_flag, (SELECT count(*) FROM m m2 WHERE m2.lan = m.lan) AS tapes_matured,
       CASE WHEN dpd = 0 THEN 'High' ELSE 'Medium' END AS severity,
       CASE WHEN dpd = 0 THEN 'matured, outstanding, DPD 0' ELSE 'matured and overdue' END AS reason
FROM m WHERE tape = {{as_on_date}}
