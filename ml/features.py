"""
ml/features.py
==============
Builds RFM (Recency, Frequency, Monetary) features from the transactions
table in MySQL. Outputs a clean customer-level DataFrame ready for K-Means.

Usage (standalone):
    python ml/features.py

Returns:
    pd.DataFrame with columns: customer_id, recency, frequency, monetary,
                                recency_scaled, frequency_scaled, monetary_scaled
"""

import os
import urllib.parse
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sklearn.preprocessing import StandardScaler
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# DB connection
# ---------------------------------------------------------------------------

def get_engine():
    host    = os.getenv("MYSQL_HOST", "localhost")
    port    = os.getenv("MYSQL_PORT", "3306")
    user    = os.getenv("MYSQL_USER", "root")
    raw_pw  = os.getenv("MYSQL_PASSWORD", "")
    db      = os.getenv("MYSQL_DB", "retail_db")
    password = urllib.parse.quote_plus(raw_pw)
    url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{db}?charset=utf8mb4"
    ssl_ca = os.getenv("MYSQL_SSL_CA")   # set in the cloud, where the database requires TLS
    connect_args = {"ssl": {"ca": ssl_ca}} if ssl_ca else {}
    return create_engine(url, pool_pre_ping=True,
                         connect_args=connect_args)


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------

def build_rfm(engine) -> pd.DataFrame:
    """
    Pulls transactions from MySQL and computes RFM at the customer level.

    Recency   — days since last purchase (lower = more recent = better)
    Frequency — number of unique invoices
    Monetary  — total revenue (quantity * unit_price)

    Guest rows (customer_id IS NULL) are excluded — no customer to cluster.
    Cancellations (invoice_no starts 'C') and returns (quantity < 0) are excluded.
    """
    query = text("""
        SELECT
            customer_id,
            invoice_no,
            invoice_date,
            quantity * unit_price AS revenue
        FROM transactions
        WHERE customer_id IS NOT NULL
          AND quantity > 0
          AND unit_price > 0
          AND invoice_no NOT LIKE 'C%'
    """)

    print("[INFO] Loading transactions from MySQL …")
    df = pd.read_sql(query, engine)
    print(f"[INFO] Loaded {len(df):,} qualifying transaction rows.")

    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    reference_date = df["invoice_date"].max() + pd.Timedelta(days=1)
    print(f"[INFO] Reference date for recency: {reference_date.date()}")

    rfm = df.groupby("customer_id").agg(
        recency   = ("invoice_date", lambda x: (reference_date - x.max()).days),
        frequency = ("invoice_no",   "nunique"),
        monetary  = ("revenue",      "sum"),
    ).reset_index()

    # Remove customers with zero or negative monetary (data artefacts)
    before = len(rfm)
    rfm = rfm[rfm["monetary"] > 0]
    if before - len(rfm):
        print(f"[INFO] Removed {before - len(rfm)} customers with monetary <= 0.")

    rfm["monetary"] = rfm["monetary"].round(2)
    print(f"[INFO] RFM built for {len(rfm):,} customers.")
    return rfm


def scale_rfm(rfm: pd.DataFrame) -> tuple[pd.DataFrame, StandardScaler]:
    """
    Log-transforms recency, frequency, monetary, then applies StandardScaler.
    Returns (scaled_df, fitted_scaler).

    Frequency and monetary are heavily skewed: without the log step a few very
    large buyers get their own clusters and most customers fall into one group.
    The scaler is fitted on log1p values, so apply np.log1p before reusing it.
    """
    scaler = StandardScaler()
    features = ["recency", "frequency", "monetary"]
    rfm_scaled = rfm.copy()
    rfm_scaled[["recency_scaled", "frequency_scaled", "monetary_scaled"]] = \
        scaler.fit_transform(np.log1p(rfm[features]))
    return rfm_scaled, scaler


# ---------------------------------------------------------------------------
# Main (standalone run)
# ---------------------------------------------------------------------------

def main():
    engine = get_engine()
    rfm = build_rfm(engine)
    rfm_scaled, scaler = scale_rfm(rfm)

    print("\nRFM summary:")
    print(rfm[["recency", "frequency", "monetary"]].describe().round(2))

    print("\nFirst 5 rows (with scaled columns):")
    print(rfm_scaled.head())
    return rfm_scaled, scaler


if __name__ == "__main__":
    main()
