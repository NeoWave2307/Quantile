# Quantile backend

## One-time setup
1. Create an empty PostgreSQL database named `quantile db`.
2. Load it (WARNING: drops and recreates all tables, including comments):
   `python scripts/load.py --data-dir ../data --db $env:QUANTILE_DB` (set the variable below first).
3. `pip install -r requirements.txt` (use the same scikit-learn version that built the model).

## Run (PowerShell, from this folder)
    $env:QUANTILE_DB = "host=localhost port=5432 dbname='quantile db' user=postgres password='YOUR_PASSWORD'"
    $env:QUANTILE_SECRET = "any-long-random-text"
    uvicorn app.main:app --reload
Open http://127.0.0.1:8000

Logins (password `demo1234`): `mentor@quantile.demo`, `stu001@quantile.demo` ... `stu070@quantile.demo`

## Admin scripts (not part of the website)
    python scripts/reset_demo.py                                   # wipe live F6 data and comments
    python scripts/close_semester.py --data-dir <original CSVs> --dry-run
    python scripts/close_semester.py --data-dir <original CSVs>    # add F7 (add --force to ignore F6 gaps)
    python scripts/close_semester.py --undo                        # reopen the semester
These read the same QUANTILE_DB variable, or take --db "...".
