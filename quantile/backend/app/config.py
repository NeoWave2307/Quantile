import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_DSN = os.environ.get("QUANTILE_DB", "")          # set before starting, see README steps
SECRET = os.environ.get("QUANTILE_SECRET") or secrets.token_hex(32)
LIVE_FORTNIGHT = 6                                  # the fortnight entered live
MODEL_PATH = ROOT / "app" / "ml" / "model_f6.joblib"
SCHEMA_PATH = ROOT / "app" / "ml" / "live_schema.json"
PIPELINE_DIR = ROOT / "pipeline"
MODEL_VERSION = "build-1"
