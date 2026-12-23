"""Pull NYC 311 requests month by month and save to CSV.

Dataset: 311 Service Requests from 2020 to Present (id: erm2-nwe9)
Install: pip install requests pandas

Why this version is sturdier than the first one:
  * smaller pages (10,000 rows), which the server handles more reliably
  * each month is a separate, smaller query
  * long, patient retries on 429/5xx errors (honors the Retry-After header)
  * stable sort order (created_date, then unique_key) so paging never
    skips or repeats rows
  * every finished month is saved on its own, so a crash or Ctrl+C never
    loses the work, and rerunning skips months that are already done
  * no 1,000,000-row cap
Output: data_raw_311_<YEAR>.csv  (the file clean_311.py reads)
"""
import os
import time
import requests
import pandas as pd

URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
YEAR = 2025

# Optional free app token (register at data.cityofnewyork.us). Better: set it
# as an environment variable named NYC_APP_TOKEN so it never lands in GitHub.
APP_TOKEN = os.environ.get("NYC_APP_TOKEN")
HEADERS = {"X-App-Token": APP_TOKEN} if APP_TOKEN else {}

PAGE_SIZE = 10_000
RETRIES = 6
BACKOFF_BASE = 5            # seconds; waits 5, 10, 20, 40, 80, 160
PAUSE_BETWEEN_PAGES = 0.5   # seconds, to be polite to the server

# While testing, set this to e.g. 20_000 to download only part of each month.
# Test downloads go to a separate folder so they never mix with real ones.
MAX_ROWS_PER_MONTH = None

MONTH_DIR = "data/raw_monthly" if MAX_ROWS_PER_MONTH is None else "data/raw_monthly_TEST"
FINAL_CSV = f"data_raw_311_{YEAR}.csv"
os.makedirs(MONTH_DIR, exist_ok=True)

SELECT = ("unique_key,created_date,closed_date,agency,complaint_type,"
          "descriptor,borough,city,status")


def get_page(params):
    """Fetch one page, retrying on rate limits and server errors."""
    for attempt in range(RETRIES):
        try:
            resp = requests.get(URL, params=params, headers=HEADERS, timeout=120)
        except (requests.ConnectionError, requests.Timeout) as err:
            resp = None
            print(f"  Network problem ({type(err).__name__}).", end=" ")
        if resp is not None and resp.status_code == 200:
            return resp.json()
        if resp is not None and resp.status_code not in (429, 500, 502, 503, 504):
            resp.raise_for_status()          # 400, 401, 404: retrying won't help
        wait = BACKOFF_BASE * 2 ** attempt
        if resp is not None:
            retry_after = resp.headers.get("Retry-After", "")
            if retry_after.isdigit():
                wait = max(wait, int(retry_after))
            print(f"  Status {resp.status_code}.", end=" ")
        print(f"Retry {attempt + 1}/{RETRIES} in {wait}s...")
        time.sleep(wait)
    raise RuntimeError("Gave up after repeated errors. Rerun later; finished "
                       "months are saved and will be skipped.")


def pull_month(start):
    """Download one month; returns the saved CSV path (or None if no rows)."""
    end = start + pd.offsets.MonthBegin(1)
    path = os.path.join(MONTH_DIR, f"311_{start:%Y-%m}.csv")
    if os.path.exists(path):
        print(f"{start:%Y-%m}: already downloaded, skipping")
        return path

    where = (f"created_date >= '{start:%Y-%m-%dT00:00:00}' "
             f"AND created_date < '{end:%Y-%m-%dT00:00:00}'")
    rows, offset = [], 0
    while True:
        batch = get_page({
            "$select": SELECT,
            "$where": where,
            "$order": "created_date, unique_key",   # unique_key breaks ties
            "$limit": PAGE_SIZE,
            "$offset": offset,
        })
        rows.extend(batch)
        offset += PAGE_SIZE
        print(f"{start:%Y-%m}: {len(rows):,} rows so far")
        if len(batch) < PAGE_SIZE:
            break
        if MAX_ROWS_PER_MONTH and len(rows) >= MAX_ROWS_PER_MONTH:
            break
        time.sleep(PAUSE_BETWEEN_PAGES)

    if not rows:
        print(f"{start:%Y-%m}: no rows")
        return None
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


paths = []
for month in range(1, 13):
    p = pull_month(pd.Timestamp(YEAR, month, 1))
    if p:
        paths.append(p)

# Combine the monthly files. Read as text so nothing is silently converted.
df = pd.concat((pd.read_csv(p, dtype=str) for p in paths), ignore_index=True)
print(f"\nTotal: {df.shape[0]:,} rows, {df.shape[1]} columns")
print(df.head())

# Save the raw pull untouched. Clean in a separate step.
out = FINAL_CSV
try:
    df.to_csv(out, index=False)
except PermissionError:
    out = FINAL_CSV.replace(".csv", f"_{time.strftime('%Y%m%d_%H%M%S')}.csv")
    df.to_csv(out, index=False)
    print("Couldn't overwrite the original (probably open in another program).")
print(f"Saved {len(df):,} rows to {out}")