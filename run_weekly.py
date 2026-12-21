"""
One command for the whole weekly MIS cycle (also safe to run daily):

    1. ETL      - read the 6 trackers, clean, validate, load PostgreSQL
    2. Alerts   - list approvals / issues stuck > 7 days (Excel + HTML, optional e-mail)
    3. Export   - refresh the CSV extracts used by Looker Studio (option B)

The Looker Studio dashboard then shows the new data (live with the PostgreSQL connector).

Usage:
    python run_weekly.py
Schedule it with cron (Linux/Mac) or Task Scheduler (Windows), e.g. every Monday 08:00:
    0 8 * * 1  cd /path/to/project && python run_weekly.py >> outputs/run.log 2>&1
"""
import time

from alerts import ageing_alerts
from etl import load_trackers
from reports import export_for_looker

if __name__ == "__main__":
    t0 = time.time()
    print("== 1/3 ETL ==")
    load_trackers.run()
    print("== 2/3 Ageing alerts ==")
    ageing_alerts.run()
    print("== 3/3 Export for Looker Studio ==")
    export_for_looker.run()
    print(f"Done in {time.time() - t0:.1f} s. Open the Looker Studio dashboard to review.")
