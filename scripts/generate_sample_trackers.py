"""
Generates the 6 "scattered" Excel trackers that the system replaces, with realistic
mess (different layouts, date formats, spellings, duplicates, blank rows).

These files stand in for the real site trackers, which are confidential.
Dates are generated relative to today so that ageing alerts always have live data.

Usage:
    python scripts/generate_sample_trackers.py            # writes into data/raw_trackers/
    python scripts/generate_sample_trackers.py --seed 7   # different random data
"""
import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw_trackers"

# ---- the three HT line diversions -------------------------------------------------
LINES = {
    # code: (utility, kV, km, towers, contractor)
    "L1": ("OPTCL", 220, 9.2, 30, "Alpha Linecon Pvt Ltd"),
    "L2": ("PGCIL", 400, 12.1, 34, "Beta Powerinfra Ltd"),
    "L3": ("OGPTL", 400, 8.7, 26, "Gamma Transtech Pvt Ltd"),
}


def d(days_ago: int) -> date:
    return date.today() - timedelta(days=days_ago)


def baseline_plan():
    rows = []
    for code, (util, kv, km, towers, _c) in LINES.items():
        rows += [
            [f"{kv}kV {util} Line Diversion", code, "Tower Foundation", towers, "Nos", d(120), d(40), 0.40],
            [f"{kv}kV {util} Line Diversion", code, "Tower Erection", towers, "Nos", d(95), d(15), 0.30],
            [f"{kv}kV {util} Line Diversion", code, "Stringing", km, "Km", d(60), d(-25), 0.30],
        ]
    return pd.DataFrame(rows, columns=["Line Name", "Line Code", "Activity", "Scope Qty", "Unit",
                                       "Planned Start", "Planned Finish", "Weightage"])


def simulate_progress(rng, towers, km, speed):
    """Returns list of (date, activity, qty, remark). speed < 1 means the line is slow."""
    out = []
    fdn_done = erc_done = 0
    str_done = 0.0
    for ago in range(115, 2, -1):
        day = d(ago)
        if day.weekday() == 6:          # Sunday off
            continue
        if rng.random() < 0.12:          # hindrance day, nothing done
            out.append((day, None, 0, rng.choice(["Rain, work stopped", "ROW objection by landowner",
                                                   "Material (stub) not received", "Gang shifted to other site"])))
            continue
        if fdn_done < towers and rng.random() < 0.55 * speed:
            q = min(towers - fdn_done, rng.choice([1, 1, 2]))
            fdn_done += q
            out.append((day, "FDN", q, ""))
        if ago < 95 and erc_done < fdn_done - 2 and rng.random() < 0.45 * speed:
            q = min(fdn_done - 2 - erc_done, 1)
            erc_done += q
            out.append((day, "ERC", q, ""))
        if ago < 60 and erc_done >= 6 and str_done < km * erc_done / towers - 0.3 and rng.random() < 0.5 * speed:
            q = round(min(km - str_done, rng.choice([0.3, 0.4, 0.5, 0.6])), 1)
            str_done = round(str_done + q, 1)
            out.append((day, "STR", q, ""))
    return out


def tracker_line1(rng, path):
    """Alpha Linecon: long format, one row per tower location, dd-mm-yyyy text dates,
    2 title rows above the header, inconsistent activity spellings, blank rows."""
    _, _, km, towers, _ = LINES["L1"]
    rows, loc = [], {"FDN": 1, "ERC": 1}
    spell = {"FDN": ["Fdn", "FDN", "Foundation"], "ERC": ["Erection", "ERECTION", "Tower erection"],
             "STR": ["Stringing", "stringing", "Strg"]}
    for day, act, qty, rem in simulate_progress(rng, towers, km, 1.0):
        ds = day.strftime("%d-%m-%Y")
        if act is None:
            rows.append([ds, "", "", 0, rem])
        elif act == "STR":
            rows.append([ds, rng.choice(spell[act]), f"Sec {loc['ERC']//5+1}", qty, rem])
        else:
            for _ in range(qty):
                rows.append([ds, rng.choice(spell[act]), f"AP-{loc[act]:02d}", 1, rem])
                loc[act] += 1
        if rng.random() < 0.04:
            rows.append([None] * 5)                       # blank row
    df = pd.DataFrame(rows, columns=["Date", "Activity", "Location No", "Qty Done", "Remarks"])
    with pd.ExcelWriter(path) as xw:
        pd.DataFrame([["ALPHA LINECON PVT LTD - DAILY PROGRESS REPORT"],
                      ["Project: 220kV OPTCL Line Diversion"]]).to_excel(xw, sheet_name="DPR", header=False, index=False)
        df.to_excel(xw, sheet_name="DPR", startrow=3, index=False)


def tracker_line2(rng, path):
    """Beta Powerinfra: wide format (one column per activity), one sheet per month."""
    _, _, km, towers, _ = LINES["L2"]
    by_day = {}
    for day, act, qty, rem in simulate_progress(rng, towers, km, 0.55):   # L2 is the slow line
        r = by_day.setdefault(day, {"Date": day, "Foundation (Nos)": 0, "Erection (Nos)": 0,
                                    "Stringing (Km)": 0.0, "Remarks": ""})
        if act == "FDN": r["Foundation (Nos)"] += qty
        if act == "ERC": r["Erection (Nos)"] += qty
        if act == "STR": r["Stringing (Km)"] += qty
        if rem: r["Remarks"] = rem
    df = pd.DataFrame(sorted(by_day.values(), key=lambda r: r["Date"]))
    df["Date"] = pd.to_datetime(df["Date"])
    with pd.ExcelWriter(path) as xw:
        for period, part in df.groupby(df["Date"].dt.to_period("M")):
            part.to_excel(xw, sheet_name=period.strftime("%b-%y"), index=False)


def tracker_line3(rng, path):
    """Gamma Transtech: yyyy/mm/dd text dates, quantities sometimes typed with units
    ("0.5 km"), and some reports submitted twice (exact duplicate rows)."""
    _, _, km, towers, _ = LINES["L3"]
    names = {"FDN": "Tower Foundation", "ERC": "Tower Erection", "STR": "Conductor Stringing"}
    units = {"FDN": "Nos", "ERC": "Nos", "STR": "Km"}
    rows = []
    for day, act, qty, rem in simulate_progress(rng, towers, km, 0.9):
        if act is None:
            rows.append([day.strftime("%Y/%m/%d"), "No work", 0, "", rem])
            continue
        q = f"{qty} km" if act == "STR" and rng.random() < 0.3 else qty
        rows.append([day.strftime("%Y/%m/%d"), names[act], q, units[act], rem])
        if rng.random() < 0.06:
            rows.append(rows[-1][:])                    # duplicate submission
    pd.DataFrame(rows, columns=["Report Date", "Work Item", "Today's Progress", "Unit", "Hindrance"]) \
        .to_excel(path, sheet_name="Progress", index=False)


LINE_SPELLINGS = {
    "L1": ["L1", "Line-1 (OPTCL)", "220kV OPTCL", "Line 1"],
    "L2": ["L2", "Line-2 (PGCIL)", "400kV PGCIL", "line 2"],
    "L3": ["L3", "Line-3 (OGPTL)", "400kV OGPTL", "LINE 3"],
}


def tracker_approvals(rng, path):
    types = [("Forest clearance (Stage-I)", "State Forest Dept"), ("Tree cutting permission", "DFO"),
             ("Route / profile approval", "{util}"), ("Tower design & BOQ approval", "{util}"),
             ("Shutdown approval for crossing", "{util}"), ("Railway crossing approval", "East Coast Railway"),
             ("NH crossing approval", "NHAI"), ("ROW compensation approval", "District Collector")]
    owners = ["R. Sahu", "P. Mishra", "A. Singh", "S. Das"]
    rows, n = [], 1
    for code, (util, *_r) in LINES.items():
        for typ, auth in types:
            if rng.random() < 0.15:
                continue
            sub_ago = rng.randint(5, 110)
            pending_bias = 0.55 if code == "L2" else 0.3
            if rng.random() < pending_bias:
                status = rng.choice(["Pending", "pending ", "Under Review", "Query Raised", "UNDER REVIEW"])
                appr = None
            else:
                status = rng.choice(["Approved", "approved", "APPROVED "])
                appr = d(max(sub_ago - rng.randint(3, 40), 1))
            sub = d(sub_ago)
            sub_val = sub.strftime("%d/%m/%Y") if rng.random() < 0.5 else sub   # mixed text/real dates
            rows.append([n, rng.choice(LINE_SPELLINGS[code]), typ, auth.format(util=util), sub_val, status, appr,
                         rng.choice(owners), "" if appr else rng.choice(["Follow-up done", "Awaiting site visit",
                                                                         "Reply to query sent", ""])])
            n += 1
    rows.append([n, "L2", "Crossing approval (telecom line)", "BSNL", None, "Pending", None, "S. Das", "Date not noted"])
    pd.DataFrame(rows, columns=["S.No", "Line", "Approval Type", "Authority", "Submitted On", "Status",
                                "Approved On", "Responsible", "Remarks"]).to_excel(path, sheet_name="Approvals", index=False)


def tracker_issues(rng, path):
    cats = {
        "ROW": ["Landowner stopping work at AP-{n}", "Crop compensation dispute near AP-{n}"],
        "Material": ["Tower stubs short-supplied for AP-{n}", "Conductor drums delayed from vendor"],
        "Design": ["Revised tower schedule needed at AP-{n}", "Soil investigation mismatch at AP-{n}"],
        "Shutdown": ["Shutdown not granted for crossing span {n}", "Shutdown window cancelled by utility"],
        "Payment": ["RA bill {n} pending with finance", "Compensation cheque not released"],
        "Safety": ["Earthing kit shortage at site", "Work-at-height permit lapsed"],
    }
    rows, n = [], 1
    for code in LINES:
        for _ in range(rng.randint(9, 13)):
            cat = rng.choice(list(cats))
            raised_ago = rng.randint(2, 100)
            closed = rng.random() < (0.45 if code == "L2" else 0.65) and raised_ago > 4
            if closed:
                status, closed_on = rng.choice(["Closed", "closed", "CLOSED"]), d(raised_ago - rng.randint(1, min(raised_ago - 1, 30)))
                if rng.random() < 0.1: closed_on = None          # closed but date not filled in
            else:
                status, closed_on = rng.choice(["Open", "open", "In Progress", "WIP"]), None
            rows.append([f"ISS-{n:03d}", d(raised_ago).strftime("%d %b %Y"), rng.choice(LINE_SPELLINGS[code]), cat,
                         rng.choice(cats[cat]).format(n=rng.randint(1, 30)), rng.choice(["Site Engg", "Contractor", "Liaison", "Projects HO"]),
                         status, closed_on, rng.choice(["High", "Medium", "Low", "high"])])
            n += 1
    rows.insert(5, rows[4][:])   # a copy-pasted duplicate issue
    pd.DataFrame(rows, columns=["Issue ID", "Date Raised", "Line", "Category", "Description", "Owner",
                                "Status", "Closed On", "Impact"]).to_excel(path, sheet_name="Issues", index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tracker_line1(rng, out / "L1_OPTCL_Contractor_DPR.xlsx")
    tracker_line2(rng, out / "L2_PGCIL_Contractor_DPR.xlsx")
    tracker_line3(rng, out / "L3_OGPTL_Contractor_DPR.xlsx")
    tracker_approvals(rng, out / "Approvals_Tracker.xlsx")
    tracker_issues(rng, out / "Open_Issues_Log.xlsx")
    with pd.ExcelWriter(out / "Baseline_Plan.xlsx") as xw:
        baseline_plan().to_excel(xw, sheet_name="Plan", index=False)
    print(f"6 trackers written to {out}")


if __name__ == "__main__":
    main()
