-- =====================================================================
-- Reporting layer: views that the Looker Studio dashboard and the
-- ageing-alert job read. All "age" figures are calculated against
-- CURRENT_DATE, so the numbers are always live.
-- =====================================================================
SET search_path TO mis;

-- Configurable thresholds (alert after N days)
CREATE TABLE IF NOT EXISTS setting (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
INSERT INTO setting VALUES ('ageing_alert_days', '7') ON CONFLICT (key) DO NOTHING;

CREATE OR REPLACE FUNCTION alert_days() RETURNS INT
LANGUAGE sql STABLE AS $$ SELECT value::INT FROM mis.setting WHERE key = 'ageing_alert_days' $$;

-- ---------------------------------------------------------------------
-- 1. Progress vs plan, per line and activity
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_progress_status AS
WITH done AS (
    SELECT line_code, activity_code,
           SUM(qty_done)                                                        AS cum_done,
           SUM(qty_done) FILTER (WHERE work_date > CURRENT_DATE - 7)            AS last_7d_qty,
           MAX(work_date)                                                       AS last_reported_on
    FROM daily_progress
    GROUP BY line_code, activity_code
), calc AS (
    SELECT l.line_code, l.line_name, u.utility_code, c.contractor_name,
           a.activity_code, a.activity_name, a.unit, a.sequence_no,
           p.scope_qty, p.planned_start, p.planned_finish, p.weightage,
           COALESCE(d.cum_done, 0)    AS cum_done,
           COALESCE(d.last_7d_qty, 0) AS last_7d_qty,
           d.last_reported_on,
           LEAST(COALESCE(d.cum_done, 0) / p.scope_qty, 1)                       AS actual_pct,
           GREATEST(LEAST((CURRENT_DATE - p.planned_start)::NUMERIC
                          / NULLIF(p.planned_finish - p.planned_start, 0), 1), 0) AS planned_pct
    FROM baseline_plan p
    JOIN line l        ON l.line_code = p.line_code
    JOIN utility u     ON u.utility_code = l.utility_code
    JOIN contractor c  ON c.contractor_id = l.contractor_id
    JOIN activity a    ON a.activity_code = p.activity_code
    LEFT JOIN done d   ON d.line_code = p.line_code AND d.activity_code = p.activity_code
)
SELECT *,
       ROUND(actual_pct - planned_pct, 4)                         AS variance_pct,
       scope_qty - cum_done                                       AS balance_qty,
       CASE WHEN actual_pct >= 1                    THEN 'Completed'
            WHEN actual_pct - planned_pct < -0.10   THEN 'Behind Plan'
            ELSE 'On Track' END                                   AS progress_status
FROM calc;

-- ---------------------------------------------------------------------
-- 2. Ageing of approvals that are not yet approved
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_approval_ageing AS
SELECT a.approval_id, a.line_code, l.line_name, a.approval_type, a.authority,
       a.submitted_on, a.status, a.responsible, a.remarks,
       CURRENT_DATE - a.submitted_on                                AS age_days,
       CASE WHEN CURRENT_DATE - a.submitted_on <= 7  THEN '0-7 days'
            WHEN CURRENT_DATE - a.submitted_on <= 15 THEN '8-15 days'
            WHEN CURRENT_DATE - a.submitted_on <= 30 THEN '16-30 days'
            ELSE '30+ days' END                                     AS ageing_bucket,
       (CURRENT_DATE - a.submitted_on) > mis.alert_days()          AS is_alert
FROM approval a
JOIN line l ON l.line_code = a.line_code
WHERE a.status NOT IN ('Approved', 'Rejected');

-- ---------------------------------------------------------------------
-- 3. Ageing of issues that are not closed
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_issue_ageing AS
SELECT i.issue_id, i.line_code, l.line_name, i.category, i.description, i.owner,
       i.status, i.impact, i.raised_on,
       CURRENT_DATE - i.raised_on                                   AS age_days,
       CASE WHEN CURRENT_DATE - i.raised_on <= 7  THEN '0-7 days'
            WHEN CURRENT_DATE - i.raised_on <= 15 THEN '8-15 days'
            WHEN CURRENT_DATE - i.raised_on <= 30 THEN '16-30 days'
            ELSE '30+ days' END                                     AS ageing_bucket,
       (CURRENT_DATE - i.raised_on) > mis.alert_days()             AS is_alert
FROM issue i
JOIN line l ON l.line_code = i.line_code
WHERE i.status <> 'Closed';

-- ---------------------------------------------------------------------
-- 4. Ageing alerts: everything stuck for more than N (default 7) days
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_ageing_alerts AS
SELECT 'Approval'::TEXT AS item_type, approval_id AS item_id, line_code, line_name,
       approval_type || ' (' || authority || ')' AS item, status,
       responsible AS owner, submitted_on AS since, age_days, ageing_bucket, NULL::TEXT AS impact
FROM v_approval_ageing WHERE is_alert
UNION ALL
SELECT 'Issue', issue_id, line_code, line_name,
       category || ': ' || description, status, owner, raised_on, age_days, ageing_bucket, impact
FROM v_issue_ageing WHERE is_alert;

-- ---------------------------------------------------------------------
-- 5. One row per line for the management summary
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_line_summary AS
SELECT l.line_code, l.line_name, l.voltage_kv, l.length_km, l.utility_code, c.contractor_name,
       ROUND(SUM(ps.weightage * ps.actual_pct)  / SUM(ps.weightage), 4) AS overall_actual_pct,
       ROUND(SUM(ps.weightage * ps.planned_pct) / SUM(ps.weightage), 4) AS overall_planned_pct,
       ROUND((SUM(ps.weightage * ps.actual_pct) - SUM(ps.weightage * ps.planned_pct))
             / SUM(ps.weightage), 4)                                    AS overall_variance_pct,
       (SELECT COUNT(*) FROM v_approval_ageing x WHERE x.line_code = l.line_code)              AS pending_approvals,
       (SELECT COUNT(*) FROM v_approval_ageing x WHERE x.line_code = l.line_code AND x.is_alert) AS approvals_over_limit,
       (SELECT COUNT(*) FROM v_issue_ageing x    WHERE x.line_code = l.line_code)              AS open_issues,
       (SELECT COUNT(*) FROM v_issue_ageing x    WHERE x.line_code = l.line_code AND x.is_alert) AS issues_over_limit,
       (SELECT COUNT(*) FROM hindrance_log h     WHERE h.line_code = l.line_code
                                                   AND h.work_date > CURRENT_DATE - 30)        AS hindrance_days_30d
FROM line l
JOIN contractor c         ON c.contractor_id = l.contractor_id
JOIN v_progress_status ps ON ps.line_code = l.line_code
GROUP BY l.line_code, l.line_name, l.voltage_kv, l.length_km, l.utility_code, c.contractor_name;

-- ---------------------------------------------------------------------
-- 6. Weekly progress trend (for the line chart)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_weekly_progress AS
SELECT dp.line_code, dp.activity_code, a.activity_name, a.unit,
       DATE_TRUNC('week', dp.work_date)::DATE AS week_start,
       SUM(dp.qty_done)                       AS qty_done,
       SUM(SUM(dp.qty_done)) OVER (PARTITION BY dp.line_code, dp.activity_code
                                   ORDER BY DATE_TRUNC('week', dp.work_date))   AS cum_qty,
       ROUND(SUM(SUM(dp.qty_done)) OVER (PARTITION BY dp.line_code, dp.activity_code
                                   ORDER BY DATE_TRUNC('week', dp.work_date)) / MAX(p.scope_qty), 4) AS cum_pct
FROM daily_progress dp
JOIN activity a      ON a.activity_code = dp.activity_code
JOIN baseline_plan p ON p.line_code = dp.line_code AND p.activity_code = dp.activity_code
GROUP BY dp.line_code, dp.activity_code, a.activity_name, a.unit, DATE_TRUNC('week', dp.work_date);

-- ---------------------------------------------------------------------
-- 7. Headline KPIs (scorecards) - one row
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_portfolio_kpis AS
SELECT ROUND(SUM(s.overall_actual_pct  * s.length_km) / SUM(s.length_km), 4) AS portfolio_actual_pct,
       ROUND(SUM(s.overall_planned_pct * s.length_km) / SUM(s.length_km), 4) AS portfolio_planned_pct,
       SUM(s.pending_approvals)                                              AS pending_approvals,
       SUM(s.open_issues)                                                    AS open_issues,
       SUM(s.approvals_over_limit + s.issues_over_limit)                     AS items_over_limit,
       SUM(s.length_km)                                                      AS total_length_km,
       (SELECT MAX(finished_at) FROM etl_run WHERE status = 'SUCCESS')       AS data_refreshed_at
FROM v_line_summary s;
