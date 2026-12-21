"""
Exports the reporting views to CSV for the Looker Studio dashboard.

Two ways to feed Looker Studio (see dashboard/LOOKER_STUDIO_SETUP.md):
  A. PostgreSQL connector  -> Looker Studio reads the mis.v_* views directly (live). No export needed.
  B. Google Sheets / file upload -> when the database is not reachable from the internet,
     upload these CSVs (or paste them into a Google Sheet) after every refresh.

Usage:
    python -m reports.export_for_looker
"""
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etl.config import DATABASE_URL, OUTPUT_DIR  # noqa: E402

VIEWS = ["v_portfolio_kpis", "v_line_summary", "v_progress_status", "v_weekly_progress",
         "v_approval_ageing", "v_issue_ageing", "v_ageing_alerts"]


def run():
    eng = create_engine(DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1))
    out = OUTPUT_DIR / "looker"
    out.mkdir(parents=True, exist_ok=True)
    with eng.connect() as c:
        for v in VIEWS:
            df = pd.read_sql(text(f"SELECT * FROM mis.{v}"), c)
            df.to_csv(out / f"{v}.csv", index=False)
            print(f"  {v:<20} {len(df):>4} rows -> {out / (v + '.csv')}")


if __name__ == "__main__":
    run()
