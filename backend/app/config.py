import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AWS_REGION = os.environ.get("AWS_REGION", "ap-south-1")   # credentials: AWS_PROFILE locally, IAM role on EC2
SEMESTER_ID = "SEM001"
TABLES = {"users": "QuantileUsers", "students": "QuantileStudents", "records": "QuantileAcademicRecords",
          "snaps": "QuantileRiskSnapshots", "state": "QuantileOperationalState"}
SECRET = os.environ.get("QUANTILE_SECRET", "dev-secret-change-me")
LIVE_FORTNIGHT = 6                                  # the fortnight entered live
MODEL_PATH = ROOT / "app" / "ml" / "model_f6.joblib"
SCHEMA_PATH = ROOT / "app" / "ml" / "live_schema.json"
PIPELINE_DIR = ROOT / "pipeline"
MODEL_VERSION = "build-1"
