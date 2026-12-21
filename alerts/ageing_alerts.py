"""
Ageing alerts: flags approvals and issues stuck for more than N days (default 7,
set in mis.setting 'ageing_alert_days').

Output every run:
  outputs/alerts/ageing_alerts_<date>.xlsx   (one sheet per line + an 'All' sheet)
  outputs/alerts/ageing_alerts_<date>.html   (same list, ready to paste in an e-mail)
and, if SMTP_* / ALERT_TO are set in .env, the HTML is e-mailed to the owners' group.

Usage:
    python -m alerts.ageing_alerts
"""
import smtplib
import sys
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etl.config import (ALERT_FROM, ALERT_TO, DATABASE_URL, OUTPUT_DIR, SMTP_HOST, SMTP_PASSWORD,  # noqa: E402
                        SMTP_PORT, SMTP_USER)

QUERY = """
SELECT item_type, item_id, line_code, line_name, item, status, owner, since, age_days, ageing_bucket, impact
FROM mis.v_ageing_alerts
ORDER BY age_days DESC
"""


def fetch_alerts():
    eng = create_engine(DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1))
    with eng.connect() as c:
        limit = c.execute(text("SELECT mis.alert_days()")).scalar()
        df = pd.read_sql(text(QUERY), c)
    return df, limit


def to_html(df, limit):
    if df.empty:
        return f"<p>No approvals or issues are older than {limit} days. Nothing is stuck.</p>"
    summary = (df.groupby(["line_code", "item_type"]).size().unstack(fill_value=0)
                 .rename_axis(None, axis=1).reset_index())
    style = "border-collapse:collapse;font-family:Arial;font-size:12px"
    return (f"<h3>Ageing alert - {date.today():%d %b %Y}</h3>"
            f"<p><b>{len(df)}</b> items have been stuck for more than <b>{limit} days</b>. "
            f"Oldest first. Please update status or escalate.</p>"
            + summary.to_html(index=False, border=1).replace('<table', f'<table style="{style}"')
            + "<br>"
            + df.drop(columns=["line_name"]).to_html(index=False, border=1).replace('<table', f'<table style="{style}"'))


def send_email(html, n):
    if not (SMTP_HOST and ALERT_TO):
        print("  e-mail skipped (SMTP_HOST / ALERT_TO not set)")
        return
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Project MIS] {n} approvals/issues stuck > 7 days"
    msg["From"], msg["To"] = ALERT_FROM, ", ".join(ALERT_TO)
    msg.attach(MIMEText(html, "html"))
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.starttls()
        if SMTP_USER:
            s.login(SMTP_USER, SMTP_PASSWORD)
        s.sendmail(ALERT_FROM, ALERT_TO, msg.as_string())
    print(f"  e-mail sent to {', '.join(ALERT_TO)}")


def run():
    df, limit = fetch_alerts()
    out = OUTPUT_DIR / "alerts"
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{date.today():%Y-%m-%d}"
    with pd.ExcelWriter(out / f"ageing_alerts_{stamp}.xlsx") as xw:
        df.to_excel(xw, sheet_name="All", index=False)
        for line, part in df.groupby("line_code"):
            part.to_excel(xw, sheet_name=line, index=False)
    html = to_html(df, limit)
    (out / f"ageing_alerts_{stamp}.html").write_text(html, encoding="utf-8")

    print(f"Ageing alerts: {len(df)} items stuck > {limit} days")
    if not df.empty:
        print(df.groupby(["line_code", "item_type"]).size().unstack(fill_value=0).to_string())
    send_email(html, len(df))
    return df


if __name__ == "__main__":
    run()
