"""
ml/cluster.py
=============
Fits K-Means (k=4) on the RFM feature matrix, assigns human-readable
persona labels to each cluster, and writes segment_id + segment_label
back to the customers table in MySQL.

Usage:
    python ml/cluster.py

Persona label logic (derived from centroid values, not hard-coded order):
    Champions     — low recency, high frequency, high monetary
    Loyal         — moderate recency, high frequency, moderate monetary
    At Risk       — high recency, moderate frequency, high monetary
    Hibernating   — high recency, low frequency, low monetary
"""

import os
import sys
import urllib.parse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from dotenv import load_dotenv
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Ensure project root is on sys.path so "from ml.features" works when run as subprocess
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

# Persona label mapping: based on which cluster has the lowest/highest
# centroid values on recency (lower=better) and monetary (higher=better).
# Assigned dynamically in assign_personas() below.
PERSONAS = ["Champions", "Loyal", "At Risk", "Hibernating"]
N_CLUSTERS = 4
RANDOM_STATE = 42


# ---------------------------------------------------------------------------
# DB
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
# Elbow + Silhouette diagnostic (optional but useful for portfolio)
# ---------------------------------------------------------------------------

def plot_elbow(X: np.ndarray, max_k: int = 8, save_path: Path = None):
    inertias = []
    sil_scores = []
    ks = range(2, max_k + 1)

    for k in ks:
        km = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=10)
        labels = km.fit_predict(X)
        inertias.append(km.inertia_)
        sil_scores.append(silhouette_score(X, labels, sample_size=5000,
                                           random_state=RANDOM_STATE))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    ax1.plot(ks, inertias, marker='o', color='steelblue')
    ax1.set_title('Elbow Method — Inertia vs k')
    ax1.set_xlabel('Number of clusters (k)')
    ax1.set_ylabel('Inertia')
    ax1.axvline(x=N_CLUSTERS, color='red', linestyle='--', label=f'Chosen k={N_CLUSTERS}')
    ax1.legend()

    ax2.plot(ks, sil_scores, marker='o', color='coral')
    ax2.set_title('Silhouette Score vs k')
    ax2.set_xlabel('Number of clusters (k)')
    ax2.set_ylabel('Silhouette Score')
    ax2.axvline(x=N_CLUSTERS, color='red', linestyle='--', label=f'Chosen k={N_CLUSTERS}')
    ax2.legend()

    plt.tight_layout()
    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches='tight')
        print(f"[INFO] Elbow plot saved to {save_path}")
    plt.close(fig)

    print(f"\n[INFO] Silhouette scores by k:")
    for k, s in zip(ks, sil_scores):
        print(f"       k={k}  ->  {s:.4f}")


# ---------------------------------------------------------------------------
# Persona assignment
# ---------------------------------------------------------------------------

def assign_personas(centroids_df: pd.DataFrame) -> dict:
    """
    Assigns persona labels to cluster IDs based on centroid positions.

    Strategy (in original, unscaled feature space):
      - Rank clusters by recency (ascending — lower = more recent)
      - Rank clusters by monetary (descending — higher = more spend)
      - Champions: lowest recency + highest monetary  → rank_r=0, rank_m=0
      - Loyal    : low recency + moderate monetary    → rank_r=1, rank_m=1
      - At Risk  : high recency + high monetary       → rank_r=2, rank_m=2 (was good, now gone)
      - Hibernating: highest recency + lowest monetary → rank_r=3, rank_m=3

    Returns: {cluster_id (int): persona_label (str)}
    """
    df = centroids_df.copy()

    # Composite score: low recency is good, high monetary is good
    # Normalise each to [0,1], then score = (1 - recency_norm) + monetary_norm
    r_min, r_max = df["recency"].min(),   df["recency"].max()
    m_min, m_max = df["monetary"].min(),  df["monetary"].max()
    f_min, f_max = df["frequency"].min(), df["frequency"].max()

    df["recency_norm"]   = (df["recency"]   - r_min) / max(r_max - r_min, 1)
    df["monetary_norm"]  = (df["monetary"]  - m_min) / max(m_max - m_min, 1)
    df["frequency_norm"] = (df["frequency"] - f_min) / max(f_max - f_min, 1)

    # Composite: higher = better customer
    df["score"] = (
        (1 - df["recency_norm"]) * 0.4 +
        df["monetary_norm"]      * 0.4 +
        df["frequency_norm"]     * 0.2
    )
    df_sorted = df.sort_values("score", ascending=False).reset_index()

    label_map = {}
    for rank, row in df_sorted.iterrows():
        label_map[int(row["cluster_id"])] = PERSONAS[rank]

    return label_map


# ---------------------------------------------------------------------------
# Main clustering pipeline
# ---------------------------------------------------------------------------

def run_clustering():
    # Import here to avoid circular dependency if called from API
    from ml.features import build_rfm, scale_rfm

    engine = get_engine()

    # Build features
    rfm = build_rfm(engine)
    rfm_scaled, scaler = scale_rfm(rfm)

    X = rfm_scaled[["recency_scaled", "frequency_scaled", "monetary_scaled"]].values

    # Optional elbow diagnostic
    print("[INFO] Running elbow diagnostic …")
    elbow_path = PROJECT_ROOT / "ml" / "elbow_plot.png"
    plot_elbow(X, max_k=8, save_path=elbow_path)

    # Fit K-Means
    print(f"\n[INFO] Fitting K-Means with k={N_CLUSTERS} …")
    km = KMeans(n_clusters=N_CLUSTERS, random_state=RANDOM_STATE, n_init=10, max_iter=300)
    rfm_scaled["cluster_id"] = km.fit_predict(X)

    # Silhouette on final model
    sil = silhouette_score(X, rfm_scaled["cluster_id"], sample_size=5000, random_state=RANDOM_STATE)
    print(f"[INFO] Silhouette score (k={N_CLUSTERS}): {sil:.4f}")

    # Centroids in original feature space (inverse transform)
    centroids_scaled = km.cluster_centers_
    centroids_orig   = scaler.inverse_transform(centroids_scaled)
    centroids_df = pd.DataFrame(centroids_orig, columns=["recency", "frequency", "monetary"])
    centroids_df["cluster_id"] = range(N_CLUSTERS)

    print("\n[INFO] Cluster centroids (original scale):")
    print(centroids_df.round(2).to_string(index=False))

    # Assign personas
    label_map = assign_personas(centroids_df)
    rfm_scaled["segment_label"] = rfm_scaled["cluster_id"].map(label_map)
    rfm_scaled.rename(columns={"cluster_id": "segment_id"}, inplace=True)

    # Cluster summary
    summary = rfm_scaled.groupby(["segment_id", "segment_label"]).agg(
        count     = ("customer_id",  "count"),
        avg_recency   = ("recency",   "mean"),
        avg_frequency = ("frequency", "mean"),
        avg_monetary  = ("monetary",  "mean"),
    ).round(2).reset_index()
    print("\n[INFO] Cluster summary:")
    print(summary.to_string(index=False))

    # Save model + scaler
    model_path  = PROJECT_ROOT / "ml" / "kmeans_model.pkl"
    scaler_path = PROJECT_ROOT / "ml" / "scaler.pkl"
    joblib.dump(km,     model_path)
    joblib.dump(scaler, scaler_path)
    print(f"\n[INFO] Model saved  -> {model_path}")
    print(f"[INFO] Scaler saved -> {scaler_path}")

    # Write segment_id + segment_label back to customers table
    print("[INFO] Updating customers table with segment assignments …")
    update_customers(engine, rfm_scaled[["customer_id", "segment_id", "segment_label"]])

    print("\n[DONE] Clustering complete.")
    return rfm_scaled, label_map


def update_customers(engine, seg_df: pd.DataFrame):
    """Bulk-update customers.segment_id and customers.segment_label."""
    with engine.begin() as conn:
        # Reset first
        conn.execute(text("UPDATE customers SET segment_id = NULL, segment_label = NULL"))

        for _, row in seg_df.iterrows():
            conn.execute(
                text("""
                    UPDATE customers
                    SET segment_id = :sid, segment_label = :slabel
                    WHERE customer_id = :cid
                """),
                {"sid": int(row["segment_id"]),
                 "slabel": row["segment_label"],
                 "cid": int(row["customer_id"])}
            )
    print(f"[INFO] Updated {len(seg_df):,} customer rows.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    run_clustering()
