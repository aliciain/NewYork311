"""Load the cleaned 311 CSV into SQLite and run sql/analysis.sql.

Input:  data/clean/311_clean_2025.csv   (from clean_311.py)
        sql/analysis.sql
Output: data/311.db
        data/results/<query_name>.csv   (one file per query, for Tableau)

Usage:  python run_sql.py [clean_csv] [sql_file] [out_dir]
Install: pip install pandas   (sqlite3 is built into Python)
"""
import os
import re
import sqlite3
import sys
import pandas as pd

CLEAN_CSV = sys.argv[1] if len(sys.argv) > 1 else "data/clean/311_clean_2025.csv"
SQL_FILE = sys.argv[2] if len(sys.argv) > 2 else "sql/analysis.sql"
OUT_DIR = sys.argv[3] if len(sys.argv) > 3 else "data"
RESULTS_DIR = os.path.join(OUT_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

# ---------------------------------------------------------------
# 1. Load the clean CSV into a SQLite table
# ---------------------------------------------------------------
df = pd.read_csv(CLEAN_CSV, low_memory=False)
for col in ["is_open", "closed_before_created", "extreme_resolution"]:
    df[col] = df[col].astype(str).str.lower().eq("true").astype(int)

db_path = os.path.join(OUT_DIR, "311.db")
con = sqlite3.connect(db_path)
df.to_sql("requests", con, if_exists="replace", index=False)
con.execute("CREATE INDEX IF NOT EXISTS idx_borough ON requests(borough)")
con.execute("CREATE INDEX IF NOT EXISTS idx_type ON requests(complaint_type)")
print(f"Loaded {len(df):,} rows into {db_path}\n")

# ---------------------------------------------------------------
# 2. Split the .sql file into named blocks and run each one
# ---------------------------------------------------------------
sql_text = open(SQL_FILE, encoding="utf-8").read()
blocks = re.split(r"^-- name:\s*(\w+)\s*$", sql_text, flags=re.MULTILINE)
# re.split gives: [preamble, name1, body1, name2, body2, ...]

if len(blocks) < 3:
    sys.exit(f"ERROR: no '-- name: <query_name>' lines found in {SQL_FILE}.\n"
             "Each query must start with a line like:  -- name: q3_median_by_borough")

saved = 0
for name, body in zip(blocks[1::2], blocks[2::2]):
    print(f"=== {name} ===")
    statements = [s.strip() for s in body.split(";") if s.strip()]
    result = None
    for stmt in statements:
        # drop comment lines, then look at the first keyword
        code = "\n".join(l for l in stmt.splitlines()
                         if l.strip() and not l.strip().startswith("--"))
        if not code:
            continue
        if code.upper().startswith(("SELECT", "WITH")):
            result = pd.read_sql_query(code, con)   # queries return a table
        else:
            con.execute(code)                       # CREATE / DROP views
    if result is not None:
        print(result.to_string(index=False), "\n")
        result.to_csv(os.path.join(RESULTS_DIR, f"{name}.csv"), index=False)
        saved += 1
    else:
        print("(no SELECT query in this block, nothing to save)\n")

con.commit()
con.close()
print(f"Saved {saved} result file(s) to {os.path.abspath(RESULTS_DIR)}")