-- BR-09 Manual Overrides: changes to override fields (rate, status, DPD, stage, due date,
-- waivers, interest reversal). The same user making and approving is High; a user making
-- more than user_share_pct of all overrides, or overrides in the last cutoff_window_days of
-- the period, is Medium.
-- requires: audit_trail_change_log
-- param override_fields = ['ROI', 'ROI_PCT', 'LOAN_STATUS', 'DPD', 'STAGE', 'ASSET_CLASS', 'NPA_FLAG', 'DUE_DATE', 'EMI_DATE', 'WAIVER', 'WAIVER_AMOUNT', 'INTEREST_REVERSAL', 'PROVISION', 'TENURE', 'EMI_AMOUNT']
-- param user_share_pct = 25
-- param cutoff_window_days = 5
WITH o AS (
  SELECT * FROM silver_audit_trail_change_log
  WHERE list_contains(CAST({{override_fields}} AS VARCHAR[]), upper(field_changed))),
u AS (SELECT maker_id, count(*) AS n, count(*) / sum(count(*)) OVER () * 100 AS share FROM o GROUP BY maker_id)
SELECT o.maker_id || '|' || o.lan || '|' || o.field_changed || '|' || CAST(CAST(o.change_date AS DATE) AS VARCHAR)
         AS entity_id, 'override' AS entity_type, o.maker_id, o.checker_id, o.lan, o.field_changed, o.old_value,
       o.new_value, CAST(o.change_date AS DATE) AS change_date, u.n AS user_overrides,
       concat_ws('; ', CASE WHEN o.maker_id = o.checker_id THEN 'same user made and approved' END,
                       CASE WHEN u.share > {{user_share_pct}} AND u.n >= 5 THEN 'user makes many overrides' END,
                       CASE WHEN CAST(o.change_date AS DATE) > {{period_end}} - to_days(CAST({{cutoff_window_days}} AS INTEGER))
                            THEN 'override near period end' END) AS reason,
       CASE WHEN o.maker_id = o.checker_id THEN 'High' ELSE 'Medium' END AS severity,
       o._row_no AS source_row_no, o._load_id AS source_load_id
FROM o JOIN u USING (maker_id)
WHERE o.maker_id = o.checker_id OR (u.share > {{user_share_pct}} AND u.n >= 5)
   OR CAST(o.change_date AS DATE) > {{period_end}} - to_days(CAST({{cutoff_window_days}} AS INTEGER))
