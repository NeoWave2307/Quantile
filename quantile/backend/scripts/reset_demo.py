"""Wipe live fortnight-6 data so the demo can be run again. Seeded F1-F5 data is kept.
   python scripts/reset_demo.py --db "host=localhost dbname='quantile db' user=postgres password='...'"
"""
import argparse
import os
import sys

import psycopg2

ap = argparse.ArgumentParser()
ap.add_argument("--db", default=os.environ.get("QUANTILE_DB", ""))
a = ap.parse_args()
if not a.db:
    sys.exit("Give --db or set QUANTILE_DB")

con = psycopg2.connect(a.db)
with con, con.cursor() as cur:
    cur.execute("SELECT EXISTS (SELECT 1 FROM attendance WHERE fortnight = 7)")
    if cur.fetchone()[0]:
        sys.exit("The semester is closed. Run close_semester.py --undo first.")
    for t in ("attendance", "assessments", "engagement"):
        cur.execute(f"DELETE FROM {t} WHERE source = 'live'")
        print(f"{t}: removed {cur.rowcount} live rows")
    cur.execute("DELETE FROM risk_snapshots WHERE fortnight = 6")
    print(f"risk_snapshots: removed {cur.rowcount} fortnight 6 results (mentor comments included)")
print("Done.")
