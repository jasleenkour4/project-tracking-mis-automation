"""
ETL: reads the 6 Excel trackers, cleans and validates them with pandas, and loads them
into PostgreSQL as one source of truth. Every run is logged in mis.etl_run / etl_file_log,
and every rejected row is kept in mis.etl_reject with the reason.

Load strategy: the trackers are cumulative (they hold the full history), so each table is
refreshed from its source file inside ONE transaction - if anything fails, nothing changes
and the dashboard keeps showing the last good data.

Usage:
    python -m etl.load_trackers            # from the project root
"""
import json
import sys
from datetime import datetime

import psycopg2
from psycopg2.extras import execute_values

from etl import cleaning
from etl.config import DATABASE_URL, TRACKER_DIR, TRACKERS


def _rows(df, cols):
    return [tuple(None if (v is None or v != v) else v for v in rec) for rec in df[cols].itertuples(index=False)] if len(df) else []


def replace_table(cur, table, df, cols, where_sql=None, where_args=()):
    """Delete the rows that came from this source, then insert the fresh ones."""
    cur.execute(f"DELETE FROM mis.{table}" + (f" WHERE {where_sql}" if where_sql else ""), where_args)
    rows = _rows(df, cols)
    if rows:
        execute_values(cur, f"INSERT INTO mis.{table} ({', '.join(cols)}) VALUES %s", rows)
    return len(rows)


def run():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("INSERT INTO mis.etl_run DEFAULT VALUES RETURNING run_id")
    run_id = cur.fetchone()[0]
    conn.commit()                                  # the run is logged even if the load fails
    print(f"ETL run {run_id} started {datetime.now():%Y-%m-%d %H:%M:%S}")

    file_stats, all_rejects = [], []
    try:
        missing = [f for f in TRACKERS.values() if not (TRACKER_DIR / f).exists()]
        if missing:
            raise FileNotFoundError(f"Tracker(s) not found in {TRACKER_DIR}: {missing}")

        def log(fname, read, loaded, rej):
            file_stats.append((run_id, fname, read, loaded, len([r for r in rej if not r['reason'].startswith('WARNING')])))
            all_rejects.extend((run_id, fname, r["source_row"], r["reason"], json.dumps(r["raw_record"])) for r in rej)
            print(f"  {fname:<34} read {read:>4}  loaded {loaded:>4}  rejected/warnings {len(rej):>3}")

        # 1. Baseline plan (must load first: progress % depends on it)
        f = TRACKERS["baseline"]
        df, rej = cleaning.parse_baseline(TRACKER_DIR / f)
        n = replace_table(cur, "baseline_plan", df,
                          ["line_code", "activity_code", "scope_qty", "planned_start", "planned_finish", "weightage"])
        log(f, len(df) + len(rej), n, rej)

        # 2-4. Contractor DPRs -> daily_progress + hindrance_log
        for key, parser in (("dpr_l1", cleaning.parse_dpr_l1), ("dpr_l2", cleaning.parse_dpr_l2), ("dpr_l3", cleaning.parse_dpr_l3)):
            f = TRACKERS[key]
            prog, hind, rej = parser(TRACKER_DIR / f)
            prog = prog.assign(source_file=f) if len(prog) else prog
            hind = hind.assign(source_file=f) if len(hind) else hind
            n = replace_table(cur, "daily_progress", prog,
                              ["line_code", "activity_code", "work_date", "qty_done", "remarks", "source_file"],
                              "source_file = %s", (f,))
            replace_table(cur, "hindrance_log", hind, ["line_code", "work_date", "reason", "source_file"],
                          "source_file = %s", (f,))
            log(f, n + len(hind) + len(rej), n, rej)

        # 5. Approvals
        f = TRACKERS["approvals"]
        df, rej = cleaning.parse_approvals(TRACKER_DIR / f)
        df = df.assign(source_file=f)
        n = replace_table(cur, "approval", df, ["approval_id", "line_code", "approval_type", "authority", "submitted_on",
                                                 "status", "approved_on", "responsible", "remarks", "source_file"])
        log(f, n + len([r for r in rej if not r["reason"].startswith("WARNING")]), n, rej)

        # 6. Issues
        f = TRACKERS["issues"]
        df, rej = cleaning.parse_issues(TRACKER_DIR / f)
        df = df.assign(source_file=f)
        n = replace_table(cur, "issue", df, ["issue_id", "line_code", "raised_on", "category", "description", "owner",
                                              "status", "closed_on", "impact", "source_file"])
        log(f, n + len([r for r in rej if not r["reason"].startswith("WARNING")]), n, rej)

        execute_values(cur, "INSERT INTO mis.etl_file_log VALUES %s", file_stats)
        if all_rejects:
            execute_values(cur, "INSERT INTO mis.etl_reject (run_id, source_file, source_row, reason, raw_record) VALUES %s",
                           all_rejects)
        cur.execute("UPDATE mis.etl_run SET status='SUCCESS', finished_at=now(), message=%s WHERE run_id=%s",
                    (f"{sum(s[3] for s in file_stats)} rows loaded, {len(all_rejects)} rejects/warnings", run_id))
        conn.commit()
        print(f"ETL run {run_id} SUCCESS - details: SELECT * FROM mis.etl_reject WHERE run_id = {run_id};")
        return run_id
    except Exception as exc:                       # roll back the data, keep the failure on record
        conn.rollback()
        cur.execute("UPDATE mis.etl_run SET status='FAILED', finished_at=now(), message=%s WHERE run_id=%s",
                    (str(exc)[:1000], run_id))
        conn.commit()
        print(f"ETL run {run_id} FAILED: {exc}", file=sys.stderr)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run()
