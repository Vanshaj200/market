"""
etl/load_data.py
================
Downloads online_retail.xlsx (if not present), cleans the data, and
bulk-inserts into MySQL:
  - transactions  (~541k rows after cleaning)
  - customers     (aggregated per customer_id)

Run:
    python etl/load_data.py

Requirements:
  - .env file in project root with MYSQL_* variables
  - MySQL running with retail_db schema already created (db/schema.sql)
"""

import os
import sys
import time
import urllib.parse
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
XLSX_PATH = DATA_DIR / "online_retail.xlsx"

DATASET_URL = (
    "https://archive.ics.uci.edu/ml/machine-learning-databases/"
    "00352/Online%20Retail.xlsx"
)

CHUNK_SIZE = 10_000   # rows per INSERT batch

load_dotenv(PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_engine():
    host = os.getenv("MYSQL_HOST", "localhost")
    port = os.getenv("MYSQL_PORT", "3306")
    user = os.getenv("MYSQL_USER", "root")
    raw_pw = os.getenv("MYSQL_PASSWORD", "")
    db = os.getenv("MYSQL_DB", "retail_db")

    # @ in password must be URL-encoded
    password = urllib.parse.quote_plus(raw_pw)
    url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{db}?charset=utf8mb4"
    ssl_ca = os.getenv("MYSQL_SSL_CA")   # set in the cloud, where the database requires TLS
    connect_args = {"ssl": {"ca": ssl_ca}} if ssl_ca else {}
    return create_engine(url, pool_pre_ping=True,
                         connect_args=connect_args)


def download_xlsx():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if XLSX_PATH.exists():
        print(f"[INFO] Dataset already exists at {XLSX_PATH} — skipping download.")
        return

    print(f"[INFO] Downloading dataset from UCI repository …")
    print(f"       URL: {DATASET_URL}")
    print(f"       This file is ~23 MB. ETA ~30s on a typical connection.")

    resp = requests.get(DATASET_URL, stream=True, timeout=120)
    resp.raise_for_status()

    total = int(resp.headers.get("content-length", 0))
    downloaded = 0
    with open(XLSX_PATH, "wb") as f:
        for chunk in resp.iter_content(chunk_size=65536):
            f.write(chunk)
            downloaded += len(chunk)
            if total:
                pct = downloaded / total * 100
                print(f"\r       {pct:5.1f}%  ({downloaded:,} / {total:,} bytes)", end="", flush=True)
    print(f"\n[INFO] Saved to {XLSX_PATH}")


# ---------------------------------------------------------------------------
# Load + clean
# ---------------------------------------------------------------------------

def load_and_clean() -> pd.DataFrame:
    print("[INFO] Reading Excel file (this takes ~20s for 541k rows) …")
    df = pd.read_excel(XLSX_PATH, dtype={"CustomerID": "Int64"})

    original_count = len(df)
    print(f"[INFO] Raw rows: {original_count:,}")

    # ---- Column normalisation ----
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    # UCI file uses 'customerid' (no space) after normalisation
    df.rename(columns={
        "invoiceno":   "invoice_no",
        "stockcode":   "stock_code",
        "description": "description",
        "quantity":    "quantity",
        "invoicedate": "invoice_date",
        "unitprice":   "unit_price",
        "customerid":  "customer_id",
        "country":     "country",
    }, inplace=True)

    # ---- Type coercion ----
    df["invoice_date"] = pd.to_datetime(df["invoice_date"], errors="coerce")
    df["quantity"]     = pd.to_numeric(df["quantity"],     errors="coerce")
    df["unit_price"]   = pd.to_numeric(df["unit_price"],   errors="coerce")

    # ---- Drop rows with critical nulls ----
    before = len(df)
    df.dropna(subset=["invoice_no", "stock_code", "invoice_date", "quantity", "unit_price"], inplace=True)
    print(f"[INFO] Dropped {before - len(df):,} rows with null critical fields.")

    # ---- Drop rows with zero or negative unit_price (data errors, not returns) ----
    before = len(df)
    df = df[df["unit_price"] > 0]
    print(f"[INFO] Dropped {before - len(df):,} rows with unit_price <= 0.")

    # ---- Trim string columns ----
    for col in ["invoice_no", "stock_code", "country"]:
        df[col] = df[col].astype(str).str.strip()

    df["description"] = df["description"].astype(str).str.strip().str[:500]

    # ---- customer_id: keep as nullable int ----
    # Use pd.isna() to catch both float NaN and pd.NA before casting to int
    df["customer_id"] = df["customer_id"].apply(
        lambda x: int(x) if not pd.isna(x) else None
    )

    # ---- Final round ----
    df = df[["invoice_no", "stock_code", "description", "quantity",
             "invoice_date", "unit_price", "customer_id", "country"]]
    df = df.reset_index(drop=True)

    print(f"[INFO] Clean rows: {len(df):,}  (removed {original_count - len(df):,} total)")
    return df


# ---------------------------------------------------------------------------
# Insert transactions
# ---------------------------------------------------------------------------

def insert_transactions(engine, df: pd.DataFrame):
    print(f"[INFO] Truncating transactions table …")
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE transactions"))

    total = len(df)
    chunks = (total // CHUNK_SIZE) + 1
    inserted = 0

    print(f"[INFO] Inserting {total:,} rows in chunks of {CHUNK_SIZE:,} …")
    t0 = time.time()

    for i in range(0, total, CHUNK_SIZE):
        chunk = df.iloc[i : i + CHUNK_SIZE]
        chunk.to_sql(
            name="transactions",
            con=engine,
            if_exists="append",
            index=False,
            method="multi",
        )
        inserted += len(chunk)
        elapsed = time.time() - t0
        pct = inserted / total * 100
        print(f"\r       {pct:5.1f}%  ({inserted:,} / {total:,} rows)  "
              f"[{elapsed:.0f}s elapsed]", end="", flush=True)

    print(f"\n[INFO] transactions: {inserted:,} rows inserted in {time.time()-t0:.1f}s")


# ---------------------------------------------------------------------------
# Build + insert customers aggregate
# ---------------------------------------------------------------------------

def build_and_insert_customers(engine, df: pd.DataFrame):
    print("[INFO] Building customers aggregate …")

    # Only rows with a customer_id
    cdf = df[df["customer_id"].notna()].copy()
    cdf["customer_id"] = cdf["customer_id"].astype(int)
    cdf["revenue"]     = cdf["quantity"] * cdf["unit_price"]

    # Reference date = day after last transaction in dataset
    reference_date = cdf["invoice_date"].max() + pd.Timedelta(days=1)

    agg = cdf.groupby("customer_id").agg(
        country      = ("country", "first"),
        total_spent  = ("revenue", "sum"),
        num_invoices = ("invoice_no", "nunique"),
        last_purchase= ("invoice_date", "max"),
    ).reset_index()

    agg["recency_days"] = (reference_date - agg["last_purchase"]).dt.days
    agg.drop(columns=["last_purchase"], inplace=True)
    agg["total_spent"] = agg["total_spent"].round(2)

    # segment_id / segment_label left NULL here — ml/cluster.py fills them
    agg["segment_id"]    = None
    agg["segment_label"] = None

    print(f"[INFO] Truncating customers table …")
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE customers"))

    agg.to_sql(
        name="customers",
        con=engine,
        if_exists="append",
        index=False,
        method="multi",
    )
    print(f"[INFO] customers: {len(agg):,} rows inserted.")


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify(engine):
    print("\n[INFO] Verification:")
    with engine.connect() as conn:
        tx_count   = conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar()
        cust_count = conn.execute(text("SELECT COUNT(*) FROM customers")).scalar()
        date_min   = conn.execute(text("SELECT MIN(invoice_date) FROM transactions")).scalar()
        date_max   = conn.execute(text("SELECT MAX(invoice_date) FROM transactions")).scalar()

    print(f"       transactions : {tx_count:,} rows")
    print(f"       customers    : {cust_count:,} rows")
    print(f"       date range   : {date_min}  ->  {date_max}")

    if tx_count < 400_000:
        print("[WARN] transaction count lower than expected (~400-541k). Check data/online_retail.xlsx.")
    else:
        print("[OK]  Row count looks correct.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("  Market Research Dashboard — ETL Pipeline")
    print("=" * 60)

    download_xlsx()

    df = load_and_clean()

    engine = get_engine()

    # Quick connection test
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[INFO] MySQL connection OK.")
    except Exception as e:
        print(f"[ERROR] Cannot connect to MySQL: {e}")
        print("        Check .env credentials and that the schema has been created:")
        print("        mysql -u root -p < db\\schema.sql")
        sys.exit(1)

    insert_transactions(engine, df)
    build_and_insert_customers(engine, df)
    verify(engine)

    print("\n[DONE] ETL complete. Next step: db/queries.sql")


if __name__ == "__main__":
    main()
