"""Clean the raw NYC 311 pull and log every step.

Input:  data_raw_311_2025.csv   (created by pull_311.py)
Output: data/clean/311_clean_2025.csv
        data/clean/cleaning_log.csv   (what changed at each step)
"""
import os
import pandas as pd

RAW_PATH = "data_raw_311_2025.csv"
CLEAN_DIR = "data/clean"
os.makedirs(CLEAN_DIR, exist_ok=True)

log = []


def record(step, before, after, note=""):
    """Add a row to the cleaning log and print it."""
    log.append({"step": step, "rows_before": before,
                "rows_after": after, "note": note})
    print(f"{step}: {before:,} -> {after:,}  {note}")


# ---------------------------------------------------------------
# 1. Load everything as text so nothing is silently converted
# ---------------------------------------------------------------
df = pd.read_csv(RAW_PATH, dtype=str)
df.columns = df.columns.str.strip().str.lower()
record("load raw", len(df), len(df), f"{df.shape[1]} columns")

# ---------------------------------------------------------------
# 2. Profile: percent missing per column
# ---------------------------------------------------------------
missing = (df.isna().mean() * 100).round(2).sort_values(ascending=False)
print("\nPercent missing by column:")
print(missing, "\n")
missing.to_csv(f"{CLEAN_DIR}/missing_profile.csv", header=["pct_missing"])

# ---------------------------------------------------------------
# 3. Duplicates
# ---------------------------------------------------------------
n = len(df)
df = df.drop_duplicates()
record("drop exact duplicate rows", n, len(df))

if "unique_key" in df.columns:
    n = len(df)
    df = df.drop_duplicates(subset="unique_key", keep="first")
    record("drop repeated unique_key", n, len(df))

# ---------------------------------------------------------------
# 4. Standardize text fields
# ---------------------------------------------------------------
text_cols = [c for c in ["agency", "complaint_type", "descriptor",
                         "borough", "city", "status"] if c in df.columns]
for col in text_cols:
    df[col] = (df[col].str.strip()
                      .str.replace(r"\s+", " ", regex=True)
                      .str.upper())

# 'Unspecified' is a placeholder for missing, so treat it as missing
if "borough" in df.columns:
    n_unspec = (df["borough"] == "UNSPECIFIED").sum()
    df["borough"] = df["borough"].replace("UNSPECIFIED", pd.NA)
    record("standardize text", len(df), len(df),
           f"{n_unspec:,} 'UNSPECIFIED' boroughs set to missing")

# ---------------------------------------------------------------
# 5. Parse dates (bad values become NaT instead of crashing)
# ---------------------------------------------------------------
for col in ["created_date", "closed_date"]:
    if col in df.columns:
        df[col] = pd.to_datetime(df[col], errors="coerce")

n_bad_created = df["created_date"].isna().sum()
n = len(df)
df = df.dropna(subset=["created_date"])   # a request needs a created date
record("drop rows with unparseable created_date", n, len(df),
       f"{n_bad_created:,} removed")

# ---------------------------------------------------------------
# 6. Resolution time and date-quality flags
#    Flag problems instead of deleting rows, so the decision is visible.
# ---------------------------------------------------------------
df["is_open"] = df["closed_date"].isna()
df["closed_before_created"] = df["closed_date"] < df["created_date"]

valid = ~df["is_open"] & ~df["closed_before_created"]
df["resolution_hours"] = pd.NA
df.loc[valid, "resolution_hours"] = (
    (df.loc[valid, "closed_date"] - df.loc[valid, "created_date"])
    .dt.total_seconds() / 3600
)
df["resolution_hours"] = pd.to_numeric(df["resolution_hours"])

record("compute resolution_hours", len(df), len(df),
       f"{df['is_open'].sum():,} still open, "
       f"{df['closed_before_created'].sum():,} closed before created")

# ---------------------------------------------------------------
# 7. Outlier flag (do not delete, document it)
# ---------------------------------------------------------------
cutoff = df["resolution_hours"].quantile(0.999)
df["extreme_resolution"] = df["resolution_hours"] > cutoff
record("flag extreme resolution times", len(df), len(df),
       f"above 99.9th percentile ({cutoff:,.0f} hours): "
       f"{df['extreme_resolution'].sum():,} rows")

print("\nResolution hours summary (valid rows):")
print(df["resolution_hours"].describe())

# ---------------------------------------------------------------
# 8. Save clean data and the log
# ---------------------------------------------------------------
df.to_csv(f"{CLEAN_DIR}/311_clean_2025.csv", index=False)
pd.DataFrame(log).to_csv(f"{CLEAN_DIR}/cleaning_log.csv", index=False)
print(f"\nSaved {len(df):,} clean rows to {CLEAN_DIR}/")