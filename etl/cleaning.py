"""
Cleaning / standardisation helpers + one parser per tracker.

Each parser returns (clean_dataframe, rejects) where rejects is a list of dicts
{source_row, reason, raw_record}. Parsers never touch the database.
"""
import re
from datetime import date, datetime

import pandas as pd

ACTIVITY_MAP = {  # every spelling seen in the trackers -> standard code
    "fdn": "FDN", "foundation": "FDN", "tower foundation": "FDN",
    "erection": "ERC", "tower erection": "ERC", "erc": "ERC",
    "stringing": "STR", "strg": "STR", "conductor stringing": "STR", "str": "STR",
}
APPROVAL_STATUS = {"pending": "Pending", "under review": "Under Review", "query raised": "Query Raised",
                   "approved": "Approved", "rejected": "Rejected"}
ISSUE_STATUS = {"open": "Open", "in progress": "In Progress", "wip": "In Progress", "closed": "Closed"}
IMPACT = {"high": "High", "medium": "Medium", "low": "Low"}
ACTIVITY_NAME_TO_CODE = {"Tower Foundation": "FDN", "Tower Erection": "ERC", "Stringing": "STR"}


# ----------------------------------------------------------------------------- basics
def clean_text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


def to_date(v):
    """Accepts real Excel dates and text in dd-mm-yyyy, dd/mm/yyyy, yyyy/mm/dd, '13 Oct 2026'.
    Day-first is assumed for ambiguous text (Indian convention). Returns datetime.date or None."""
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    if not s:
        return None
    if re.match(r"^\d{4}[/-]\d{1,2}[/-]\d{1,2}", s):          # yyyy/mm/dd
        ts = pd.to_datetime(s, errors="coerce", yearfirst=True)
    else:
        ts = pd.to_datetime(s, errors="coerce", dayfirst=True)
    return None if pd.isna(ts) else ts.date()


def to_number(v):
    """'0.5 km' -> 0.5 ; ' 2 ' -> 2.0 ; junk -> None"""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d+(\.\d+)?", str(v))
    return float(m.group()) if m else None


def to_line_code(v):
    """'Line-1 (OPTCL)', '220kV OPTCL', 'line 2', 'L3' ... -> 'L1' / 'L2' / 'L3'"""
    s = (clean_text(v) or "").lower()
    for code, util in (("L1", "optcl"), ("L2", "pgcil"), ("L3", "ogptl")):
        if util in s:
            return code
    m = re.search(r"(?:^l|line)\s*-?\s*([123])\b", s)
    return f"L{m.group(1)}" if m else None


def reject(rows, idx, reason, record):
    rows.append({"source_row": str(idx), "reason": reason,
                 "raw_record": {k: (None if pd.isna(v) else str(v)) for k, v in dict(record).items()}})


def drop_blank_rows(df):
    return df.dropna(how="all")


# ----------------------------------------------------------------------------- baseline
def parse_baseline(path):
    df = drop_blank_rows(pd.read_excel(path, sheet_name=0))
    out, rej = [], []
    for i, r in df.iterrows():
        line, act = to_line_code(r.get("Line Code")), ACTIVITY_NAME_TO_CODE.get(clean_text(r.get("Activity")))
        start, finish, qty = to_date(r.get("Planned Start")), to_date(r.get("Planned Finish")), to_number(r.get("Scope Qty"))
        w = to_number(r.get("Weightage"))
        if not line or not act:
            reject(rej, i + 2, "unknown line or activity", r); continue
        if not start or not finish or finish < start:
            reject(rej, i + 2, "missing or invalid planned dates", r); continue
        if not qty or qty <= 0 or w is None:
            reject(rej, i + 2, "missing scope quantity or weightage", r); continue
        out.append(dict(line_code=line, activity_code=act, scope_qty=qty, planned_start=start,
                        planned_finish=finish, weightage=w))
    return pd.DataFrame(out), rej


# ----------------------------------------------------------------------------- contractor DPRs
def _finish_progress(records, rej, line_code):
    """records: list of dicts(work_date, activity_code, qty, remarks). Validates, removes exact
    duplicates, aggregates to one row per activity per day, separates hindrance days."""
    today = date.today()
    good = []
    for rec in records:
        if rec["work_date"] is None:
            reject(rej, rec["row"], "unreadable date", rec["raw"]); continue
        if rec["work_date"] > today:
            reject(rej, rec["row"], "date in the future", rec["raw"]); continue
        if rec["qty"] is None or rec["qty"] < 0:
            reject(rej, rec["row"], "missing or negative quantity", rec["raw"]); continue
        good.append(rec)
    df = pd.DataFrame(good)
    if df.empty:
        return pd.DataFrame(), pd.DataFrame(), rej
    dup = df.duplicated(subset=["work_date", "activity_code", "qty", "loc", "remarks"], keep="first")
    for _, r in df[dup].iterrows():
        reject(rej, r["row"], "duplicate submission (exact repeat)", r["raw"])
    df = df[~dup]
    hind = df[df["activity_code"].isna() & df["remarks"].notna()]
    hind = (hind.groupby("work_date", as_index=False)["remarks"].first()
                .rename(columns={"remarks": "reason"}).assign(line_code=line_code))
    prog = df[df["activity_code"].notna() & (df["qty"] > 0)]
    prog = (prog.groupby(["work_date", "activity_code"], as_index=False)
                .agg(qty_done=("qty", "sum"),
                     remarks=("remarks", lambda s: "; ".join(sorted({x for x in s if isinstance(x, str) and x})) or None))
                .assign(line_code=line_code))
    return prog, hind, rej


def parse_dpr_l1(path):
    """Long format, title rows above the header, location-wise rows, text dates dd-mm-yyyy."""
    raw = pd.read_excel(path, sheet_name=0, header=None)
    hdr = raw.index[raw.iloc[:, 0].astype(str).str.strip().str.lower() == "date"][0]   # find header row
    df = drop_blank_rows(pd.read_excel(path, sheet_name=0, header=hdr))
    rej, recs = [], []
    for i, r in df.iterrows():
        act_txt = (clean_text(r.get("Activity")) or "").lower()
        act = ACTIVITY_MAP.get(act_txt) if act_txt else None
        if act_txt and not act:
            reject(rej, i + hdr + 2, f"unknown activity '{act_txt}'", r); continue
        recs.append(dict(row=i + hdr + 2, raw=r, work_date=to_date(r.get("Date")), activity_code=act,
                         qty=to_number(r.get("Qty Done")) or 0.0, loc=clean_text(r.get("Location No")),
                         remarks=clean_text(r.get("Remarks"))))
    return _finish_progress(recs, rej, "L1")


def parse_dpr_l2(path):
    """Wide format (one column per activity), one sheet per month."""
    cols = {"Foundation (Nos)": "FDN", "Erection (Nos)": "ERC", "Stringing (Km)": "STR"}
    rej, recs = [], []
    for sheet, df in pd.read_excel(path, sheet_name=None).items():
        df = drop_blank_rows(df)
        for i, r in df.iterrows():
            d, rem = to_date(r.get("Date")), clean_text(r.get("Remarks"))
            any_work = False
            for col, act in cols.items():
                q = to_number(r.get(col))
                if q:
                    any_work = True
                    recs.append(dict(row=f"{sheet}!{i+2}", raw=r, work_date=d, activity_code=act, qty=q, loc=None, remarks=rem))
            if not any_work:
                recs.append(dict(row=f"{sheet}!{i+2}", raw=r, work_date=d, activity_code=None, qty=0.0, loc=None, remarks=rem))
    return _finish_progress(recs, rej, "L2")


def parse_dpr_l3(path):
    """yyyy/mm/dd text dates, quantities typed with units, duplicate submissions."""
    df = drop_blank_rows(pd.read_excel(path, sheet_name=0))
    rej, recs = [], []
    for i, r in df.iterrows():
        item = (clean_text(r.get("Work Item")) or "").lower()
        act = None if item in ("", "no work") else ACTIVITY_MAP.get(item)
        if item not in ("", "no work") and not act:
            reject(rej, i + 2, f"unknown work item '{item}'", r); continue
        recs.append(dict(row=i + 2, raw=r, work_date=to_date(r.get("Report Date")), activity_code=act,
                         qty=to_number(r.get("Today's Progress")), loc=None, remarks=clean_text(r.get("Hindrance"))))
    return _finish_progress(recs, rej, "L3")


# ----------------------------------------------------------------------------- approvals
def parse_approvals(path):
    df = drop_blank_rows(pd.read_excel(path, sheet_name=0))
    out, rej = [], []
    for i, r in df.iterrows():
        line = to_line_code(r.get("Line"))
        status = APPROVAL_STATUS.get((clean_text(r.get("Status")) or "").lower())
        sub, appr = to_date(r.get("Submitted On")), to_date(r.get("Approved On"))
        sno = to_number(r.get("S.No"))
        if sno is None:
            reject(rej, i + 2, "missing S.No", r); continue
        if not line:
            reject(rej, i + 2, "line not recognised", r); continue
        if not status:
            reject(rej, i + 2, f"unknown status '{r.get('Status')}'", r); continue
        if not sub:
            reject(rej, i + 2, "submitted date missing - cannot age this approval", r); continue
        if appr and appr < sub:
            reject(rej, i + 2, "approved before submitted", r); continue
        out.append(dict(approval_id=f"APR-{int(sno):03d}", line_code=line,
                        approval_type=clean_text(r.get("Approval Type")), authority=clean_text(r.get("Authority")),
                        submitted_on=sub, status=status, approved_on=appr if status == "Approved" else None,
                        responsible=clean_text(r.get("Responsible")), remarks=clean_text(r.get("Remarks"))))
    df = pd.DataFrame(out)
    return df, rej


# ----------------------------------------------------------------------------- issues
def parse_issues(path):
    df = drop_blank_rows(pd.read_excel(path, sheet_name=0))
    out, rej, seen = [], [], set()
    for i, r in df.iterrows():
        iid = clean_text(r.get("Issue ID"))
        line = to_line_code(r.get("Line"))
        status = ISSUE_STATUS.get((clean_text(r.get("Status")) or "").lower())
        raised, closed = to_date(r.get("Date Raised")), to_date(r.get("Closed On"))
        if not iid:
            reject(rej, i + 2, "missing Issue ID", r); continue
        if iid in seen:
            reject(rej, i + 2, "duplicate Issue ID (copy-pasted row)", r); continue
        if not line or not status or not raised:
            reject(rej, i + 2, "line, status or raised date not recognised", r); continue
        if closed and closed < raised:
            reject(rej, i + 2, "closed before raised", r); continue
        if status == "Closed" and not closed:
            reject(rej, i + 2, "WARNING (row loaded): closed but 'Closed On' is blank", r)
        seen.add(iid)
        out.append(dict(issue_id=iid, line_code=line, raised_on=raised, category=clean_text(r.get("Category")),
                        description=clean_text(r.get("Description")), owner=clean_text(r.get("Owner")),
                        status=status, closed_on=closed if status == "Closed" else None,
                        impact=IMPACT.get((clean_text(r.get("Impact")) or "").lower())))
    return pd.DataFrame(out), rej
