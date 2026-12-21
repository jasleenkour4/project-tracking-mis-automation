# PRD: Project Tracking and MIS Automation System

| | |
|---|---|
| **Product** | Project Tracking and MIS Automation System |
| **Owner** | Assistant Manager, Projects and Operations |
| **Users** | Project team, site engineers, liaison team, senior management |
| **Scope** | 3 HT transmission line diversions (~30 km): 220 kV OPTCL (L1), 400 kV PGCIL (L2), 400 kV OGPTL (L3) |
| **Status** | Built (v1) |

## 1. Problem

Project status for the 3 line diversions lives in **6 separate Excel trackers**:

| # | Tracker | Kept by | Problem |
|---|---|---|---|
| 1 | L1 contractor DPR (daily progress report) | Contractor A | location-wise rows, title rows above the table, text dates `dd-mm-yyyy`, 3 spellings of each activity |
| 2 | L2 contractor DPR | Contractor B | wide layout (one column per activity), a new sheet every month |
| 3 | L3 contractor DPR | Contractor C | text dates `yyyy/mm/dd`, quantities typed as `"0.5 km"`, reports submitted twice |
| 4 | Approvals tracker | Liaison team | line written 4 different ways, mixed date formats, status in any case, missing dates |
| 5 | Open issues log | Site team | duplicate rows, status spelt differently (`WIP`, `closed`, `CLOSED`), closed items without a closing date |
| 6 | Baseline plan | Projects HO | the only place with scope and planned dates; never linked to the others |

Every week someone copies these into one MIS report by hand. It takes **about 4 hours**, it is already out of date when it is sent, and nobody sees an approval or issue that has been stuck for weeks until it causes a delay. Each day a crew stands idle waiting for an approval costs contractor idle charges.

## 2. Goals and success metrics

| Goal | Metric | Target |
|---|---|---|
| One source of truth | Trackers merged into one database | 6 of 6 |
| Faster MIS | Time to prepare weekly MIS | 4 h → 15 min |
| Live visibility | Dashboard freshness | refreshed on every run (daily or weekly) |
| Catch stuck items early | Approvals/issues open > 7 days flagged automatically | 100% flagged, every run |
| Avoid delay | Project days and contractor idle cost avoided | 10+ days, ₹5 lakh (estimate) |

## 3. Users and what they need

| User | Need |
|---|---|
| Senior management | One page: % complete vs plan per line, what is blocking, what is stuck |
| Project manager (owner) | Weekly MIS without manual copy-paste; list of stuck items to chase |
| Liaison team | Which approvals are pending, how long, with which authority |
| Site engineers / contractors | Keep using their own Excel DPR (no new tool to learn) |

## 4. Functional requirements

| ID | Requirement |
|---|---|
| FR-1 | Read all 6 trackers in their **current formats** (contractors keep their own sheets). |
| FR-2 | Standardise: dates, line names (L1/L2/L3), activity codes (FDN/ERC/STR), status values, quantities with units. |
| FR-3 | Validate: reject rows with unreadable/future dates, unknown line or activity, negative quantities, duplicates, approvals without a submitted date; keep every reject with its reason. |
| FR-4 | Load into PostgreSQL in one transaction; a failed load must not leave half-loaded data. |
| FR-5 | Log every run (start, end, status, rows read/loaded/rejected per file). |
| FR-6 | Compute progress vs plan per line and activity: cumulative quantity, actual %, planned % to date, variance, status (Completed / On Track / Behind Plan). |
| FR-7 | Compute ageing of every non-approved approval and every open issue; bucket into 0-7, 8-15, 16-30, 30+ days. |
| FR-8 | **Ageing alert:** flag every approval/issue open for more than 7 days (threshold configurable); produce an alert list (Excel + HTML) and optionally e-mail it. |
| FR-9 | Weekly MIS dashboard in **Looker Studio**: KPIs, progress vs plan, weekly trend, approvals and issues ageing, alert list, filters by line. |
| FR-10 | One command runs the whole cycle (ETL → alerts → export). |

## 5. Non-functional requirements

- Runs on a normal office laptop (Python + PostgreSQL); full cycle in under a minute.
- Re-running is safe (idempotent): the same trackers always give the same database.
- Thresholds and master data (lines, utilities, contractors) editable without code changes.
- Audit trail: every number on the dashboard can be traced back to a file and row.

## 6. Data model (summary)

Masters: `utility`, `contractor`, `line`, `activity`. Plan: `baseline_plan`. Facts: `daily_progress`, `hindrance_log`, `approval`, `issue`. Audit: `etl_run`, `etl_file_log`, `etl_reject`. Reporting views: `v_progress_status`, `v_line_summary`, `v_weekly_progress`, `v_approval_ageing`, `v_issue_ageing`, `v_ageing_alerts`, `v_portfolio_kpis`.

## 7. Out of scope (v1)

- Replacing the contractors' Excel DPRs with a data-entry app.
- Cost / billing tracking, manpower and material reconciliation.
- Scheduling (critical path) — planned % is a straight line between planned start and finish.

## 8. Assumptions and risks

| Assumption / risk | Mitigation |
|---|---|
| Contractors keep their file layout | Parsers per file; a changed layout fails loudly and the run is logged as FAILED |
| Ambiguous text dates (`10/09/2026`) | Day-first (Indian convention) is assumed, documented |
| Approval rows have no stable ID | S.No used as ID (`APR-001`); rows must not be renumbered |
| Database must be reachable by Looker Studio | Use the PostgreSQL connector on a reachable host, or the CSV / Google Sheets route |

## 9. Release plan

1. Week 1 — requirement gathering with project, liaison and site teams; this PRD.
2. Week 2 — schema + ETL for the 6 trackers; data-quality rules.
3. Week 3 — reporting views, ageing alerts, Looker Studio dashboard.
4. Week 4 — parallel run with the manual MIS, sign-off by management, switch over.
