-- RR-10 Penny-drop Check: every disbursed LAN needs a successful penny-drop on the account
-- it was paid to.
-- requires: disbursement_report, penny_check_report
WITH d AS (SELECT lan, any_value(bank_account_no) AS bank_account_no, sum(disbursed_amount) AS amt
           FROM silver_disbursement_report GROUP BY lan),
p AS (SELECT lan, any_value(bank_account_no) AS bank_account_no, any_value(penny_drop_status) AS status
      FROM silver_penny_check_report GROUP BY lan)
SELECT d.lan AS entity_id, p.status AS penny_drop_status, d.amt AS amount_at_risk,
       CASE WHEN p.lan IS NULL THEN 'no penny-drop verification'
            WHEN upper(p.status) <> 'SUCCESS' THEN 'penny-drop ' || p.status
            ELSE 'verified account differs from disbursement account' END AS reason
FROM d LEFT JOIN p USING (lan)
WHERE p.lan IS NULL OR upper(coalesce(p.status, '')) <> 'SUCCESS'
   OR p.bank_account_no IS DISTINCT FROM d.bank_account_no
