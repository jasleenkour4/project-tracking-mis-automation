# Looker Studio dashboard: weekly MIS

Looker Studio (lookerstudio.google.com) is Google's free dashboard tool. It is built in the
browser with a Google account, so the dashboard itself is not a file in this repo; this page is
the exact recipe to build it on top of the views in `sql/03_views.sql`.

## 1. Connect the data

**Option A – live (recommended): PostgreSQL connector**
1. Looker Studio → *Create* → *Data source* → **PostgreSQL**.
2. Host = your server's public IP / hostname, Port 5432, Database `project_mis`,
   user `mis_user` (create a read-only user in production). Tick *Enable SSL* if your server uses it.
3. The server must accept connections from Google's IP ranges (open port 5432 in the firewall and
   `pg_hba.conf` only for those ranges). A small cloud VM or managed Postgres (e.g. Cloud SQL) is simplest.
4. Add one data source for each view: `mis.v_portfolio_kpis`, `mis.v_line_summary`,
   `mis.v_progress_status`, `mis.v_weekly_progress`, `mis.v_approval_ageing`,
   `mis.v_issue_ageing`, `mis.v_ageing_alerts`.
5. In each data source set *Data freshness* to 1 hour (or 15 minutes).

**Option B – database on a laptop / inside the office network: CSV via Google Sheets**
1. `python run_weekly.py` writes the 7 views to `outputs/looker/*.csv`.
2. Create one Google Sheet with one tab per CSV (File → Import → Replace current sheet).
3. Looker Studio → Data source → **Google Sheets** → pick each tab.
4. Each week: run the script, re-import the CSVs (same tab names), and the dashboard updates.

## 2. Field settings (do once per data source)

- `*_pct` fields → Type *Percent* (values are fractions, 0.73 = 73%).
- `age_days` → Number, aggregation *Max*.
- `is_alert` → Boolean.
- `week_start`, `submitted_on`, `raised_on`, `since` → Date.

## 3. Pages and charts

Theme: simple light theme, one accent colour, red only for alerts. Add a **Line** drop-down
control (field `line_code`) at the top of every page; tick *Report-level* so it filters all pages.

### Page 1 – Executive summary (the weekly MIS)
| Chart | Data source | Set-up |
|---|---|---|
| Scorecard: Overall % complete | v_portfolio_kpis | metric `portfolio_actual_pct`; comparison `portfolio_planned_pct` |
| Scorecard: Pending approvals | v_portfolio_kpis | `pending_approvals` |
| Scorecard: Open issues | v_portfolio_kpis | `open_issues` |
| Scorecard: Stuck > 7 days | v_portfolio_kpis | `items_over_limit`, red font |
| Bar chart: Actual vs planned % by line | v_line_summary | dimension `line_name`; metrics `overall_actual_pct`, `overall_planned_pct` |
| Table: Line status | v_line_summary | `line_name`, `contractor_name`, `overall_variance_pct` (heat-map), `pending_approvals`, `open_issues`, `hindrance_days_30d` |
| Table: Top stuck items | v_ageing_alerts | `item_type`, `line_code`, `item`, `owner`, `age_days`; sort `age_days` desc; 10 rows |
| Text: "Data refreshed" | v_portfolio_kpis | scorecard of `data_refreshed_at` |

### Page 2 – Progress
| Chart | Data source | Set-up |
|---|---|---|
| Table: Activity progress | v_progress_status | `line_code`, `activity_name`, `scope_qty`, `cum_done`, `balance_qty`, `actual_pct` (bar), `planned_pct`, `progress_status`; conditional format: `progress_status = Behind Plan` → red |
| Time series: Cumulative % | v_weekly_progress | dimension `week_start`; breakdown `activity_name`; metric `cum_pct` |
| Column chart: Weekly output | v_weekly_progress | dimension `week_start`; breakdown `line_code`; metric `qty_done`; add an *Activity* filter control |

### Page 3 – Approvals
| Chart | Data source | Set-up |
|---|---|---|
| Stacked bar: Pending by ageing bucket | v_approval_ageing | dimension `line_code`; breakdown `ageing_bucket`; metric Record Count |
| Table: Pending approvals | v_approval_ageing | `approval_id`, `line_code`, `approval_type`, `authority`, `status`, `submitted_on`, `age_days`, `responsible`; conditional format `is_alert = true` → red row |

### Page 4 – Issues
| Chart | Data source | Set-up |
|---|---|---|
| Pie / bar: Open issues by category | v_issue_ageing | dimension `category`; Record Count |
| Stacked bar: Open issues by ageing bucket and impact | v_issue_ageing | dimension `ageing_bucket`; breakdown `impact` |
| Table: Open issues | v_issue_ageing | `issue_id`, `line_code`, `category`, `description`, `owner`, `impact`, `age_days`; red when `is_alert` |

## 4. Share and schedule

- *Share* → add management as **Viewers** (they always see live data).
- *Share* → **Schedule email delivery** → every Monday 09:00 to the management list, so the
  weekly MIS lands in their inbox as a PDF without anyone preparing it.

## 5. Weekly routine (the 15 minutes)

1. Contractors and teams update their usual Excel files in the shared folder.
2. `python run_weekly.py` (or let cron / Task Scheduler run it) – under a minute.
3. Check the ETL output for rejected rows and fix the source files if needed.
4. Open the dashboard, read page 1, add comments, chase the items in the alert list.
