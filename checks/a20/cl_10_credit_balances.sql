-- CL-10 Credit Balances: loans with a negative principal outstanding (over-collection) at
-- any tape, reported once at the latest such tape with the ageing since it first appeared.
-- requires: ead
WITH n AS (SELECT lan, tape, outstanding_principal FROM v_ead WHERE outstanding_principal < 0),
a AS (SELECT lan, min(tape) AS first_tape, max(tape) AS last_tape,
             arg_max(outstanding_principal, tape) AS credit_balance FROM n GROUP BY lan)
SELECT lan AS entity_id, last_tape AS as_on_date, first_tape, credit_balance AS actual,
       -credit_balance AS amount_at_risk, days(first_tape, last_tape) AS age_days,
       CASE WHEN days(first_tape, last_tape) <= list_extract(CAST({{ageing_buckets_days}} AS INTEGER[]), 1) THEN '0-30'
            WHEN days(first_tape, last_tape) <= list_extract(CAST({{ageing_buckets_days}} AS INTEGER[]), 2) THEN '31-90'
            WHEN days(first_tape, last_tape) <= list_extract(CAST({{ageing_buckets_days}} AS INTEGER[]), 3) THEN '91-180'
            WHEN days(first_tape, last_tape) <= list_extract(CAST({{ageing_buckets_days}} AS INTEGER[]), 4) THEN '181-365'
            ELSE '365+' END AS ageing_bucket,
       'credit balance: refund due' AS reason
FROM a
