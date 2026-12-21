"""Central settings. Everything can be overridden with environment variables (or a .env file)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://mis_user:mis_pass@localhost:5432/project_mis")
TRACKER_DIR = Path(os.getenv("TRACKER_DIR", ROOT / "data" / "raw_trackers"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", ROOT / "outputs"))

# The 6 scattered trackers this system replaces -> which parser reads each one
TRACKERS = {
    "baseline":  "Baseline_Plan.xlsx",
    "dpr_l1":    "L1_OPTCL_Contractor_DPR.xlsx",
    "dpr_l2":    "L2_PGCIL_Contractor_DPR.xlsx",
    "dpr_l3":    "L3_OGPTL_Contractor_DPR.xlsx",
    "approvals": "Approvals_Tracker.xlsx",
    "issues":    "Open_Issues_Log.xlsx",
}

# Optional e-mail for ageing alerts (leave SMTP_HOST empty to skip e-mail)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
ALERT_FROM = os.getenv("ALERT_FROM", SMTP_USER)
ALERT_TO = [a.strip() for a in os.getenv("ALERT_TO", "").split(",") if a.strip()]
