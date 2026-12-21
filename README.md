# Project Tracking and MIS Automation System

**SQL · PostgreSQL · Python (Pandas) · Looker Studio**

Merges 6 scattered Excel trackers (3 contractor DPRs, approvals tracker, issues log, baseline plan)
for 3 HT line diversions into one PostgreSQL database, feeds a Looker Studio weekly MIS dashboard,
and raises ageing alerts for approvals and issues stuck for more than 7 days.

![Architecture](docs/architecture.png)

## Results on the sample data

| Line | Actual % | Planned % | Pending approvals | Open issues |
|---|---|---|---|---|
| L1 – 220 kV OPTCL | 89% | 91% | 2 | 2 |
| L2 – 400 kV PGCIL | 50% | 91% | 6 | 5 |
| L3 – 400 kV OGPTL | 88% | 91% | 3 | 6 |

Portfolio: 73% complete vs 91% planned across ~30 km; **20 approvals/issues stuck for more than 7 days**
(flagged automatically, oldest first). The full weekly cycle (ETL → alerts → export) runs in under a second.

## What it does

- **PRD first** – `docs/PRD.md` scopes the problem, users, requirements and success metrics.
- **ETL (Python + Pandas)** – one parser per tracker handles each file's mess: title rows, wide layouts, one sheet per month,
  mixed date formats, 4 spellings of the same line, quantities typed as `"0.5 km"`, duplicate submissions.
  Bad rows are rejected with a reason and kept in `mis.etl_reject`.
- **PostgreSQL** – masters, plan, facts and an audit trail, with keys and `CHECK` constraints; loaded in one transaction
  so a failed run never leaves half-loaded data.
- **Reporting views** – progress vs plan, line summary, headline KPIs, weekly trend, approval and issue ageing.
- **Ageing alerts** – everything open > 7 days (threshold configurable in `mis.setting`) as Excel + HTML, optional e-mail.
- **Looker Studio** – a 4-page weekly MIS dashboard built on the views (`dashboard/LOOKER_STUDIO_SETUP.md`).

## Folder map

| Path | What it is |
|---|---|
| `docs/PRD.md` | Product requirements document: problem, goals, requirements, scope |
| `data/raw_trackers/` | The 6 input Excel trackers (sample data – real ones are confidential; names are fictional) |
| `sample_outputs/` | Alert files and dashboard CSVs from one run on the sample data |
| `scripts/generate_sample_trackers.py` | Re-creates realistic, messy sample trackers dated relative to today |
| `sql/01_schema.sql` | Tables: masters, plan, progress, approvals, issues, ETL audit |
| `sql/02_reference_data.sql` | Lines, utilities, contractors, activities |
| `sql/03_views.sql` | Reporting views + ageing threshold setting |
| `etl/cleaning.py` | One parser per tracker + cleaning rules |
| `etl/load_trackers.py` | Loads everything into PostgreSQL, logs the run and the rejects |
| `alerts/ageing_alerts.py` | Lists items stuck > 7 days → Excel + HTML (+ optional e-mail) |
| `reports/export_for_looker.py` | Exports the views to CSV (for the Google Sheets route) |
| `run_weekly.py` | One command: ETL → alerts → export |
| `dashboard/LOOKER_STUDIO_SETUP.md` | Exact recipe for the 4-page Looker Studio dashboard |

## Run it (about 10 minutes the first time)

1. Install **PostgreSQL 14+** and **Python 3.10+**.
2. Create the database (in `psql` as the `postgres` user):
   ```sql
   CREATE USER mis_user WITH PASSWORD 'mis_pass';
   CREATE DATABASE project_mis OWNER mis_user;
   ```
3. In this folder:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Windows   (Mac/Linux: source .venv/bin/activate)
   pip install -r requirements.txt
   copy .env.example .env          # Mac/Linux: cp .env.example .env   – edit DATABASE_URL if needed
   python scripts/generate_sample_trackers.py   # fresh sample data dated around today
   python scripts/setup_database.py             # tables, master data, views
   python run_weekly.py                         # ETL + alerts + export
   ```
4. Look at the result:
   ```sql
   SELECT * FROM mis.v_portfolio_kpis;
   SELECT * FROM mis.v_line_summary;
   SELECT * FROM mis.v_ageing_alerts ORDER BY age_days DESC;
   SELECT * FROM mis.etl_reject WHERE run_id = (SELECT MAX(run_id) FROM mis.etl_run);
   ```
   and open `outputs/alerts/ageing_alerts_<date>.xlsx`.
5. Build the dashboard: follow `dashboard/LOOKER_STUDIO_SETUP.md`.

Change the alert threshold without code: `UPDATE mis.setting SET value = '10' WHERE key = 'ageing_alert_days';`
