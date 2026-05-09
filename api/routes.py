"""
api/routes.py
=============
FastAPI route handlers.

Endpoints:
  GET /summary    — KPI cards (total revenue, customers, top country)
  GET /segments   — K-Means cluster summary with persona labels
  GET /adoption   — Monthly revenue time-series, optionally by segment
  GET /churn      — Customer-level data for churn scatter (recency vs monetary)
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from pydantic import BaseModel

from api.schemas import SummaryResponse, SegmentsResponse, SegmentItem, AdoptionResponse, AdoptionPoint
from api.main import get_db

router = APIRouter()


# ---------------------------------------------------------------------------
# GET /summary
# ---------------------------------------------------------------------------

@router.get("/summary", response_model=SummaryResponse)
def get_summary(db: Session = Depends(get_db)):
    """
    Returns store-wide KPIs:
    - Total revenue (positive transactions only)
    - Unique customer count (with customer_id)
    - Total transaction rows
    - Top country by revenue
    - Date range of the dataset
    """
    try:
        row = db.execute(text("""
            SELECT
                ROUND(SUM(quantity * unit_price), 2)   AS total_revenue,
                COUNT(DISTINCT customer_id)             AS total_customers,
                COUNT(*)                                AS total_transactions,
                MIN(invoice_date)                       AS date_min,
                MAX(invoice_date)                       AS date_max
            FROM transactions
            WHERE quantity > 0
              AND unit_price > 0
        """)).fetchone()

        top = db.execute(text("""
            SELECT country, ROUND(SUM(quantity * unit_price), 2) AS rev
            FROM transactions
            WHERE quantity > 0 AND unit_price > 0
            GROUP BY country
            ORDER BY rev DESC
            LIMIT 1
        """)).fetchone()

        return SummaryResponse(
            total_revenue       = float(row.total_revenue or 0),
            total_customers     = int(row.total_customers or 0),
            total_transactions  = int(row.total_transactions or 0),
            top_country         = top.country if top else "N/A",
            top_country_revenue = float(top.rev) if top else 0.0,
            date_min            = str(row.date_min)[:10] if row.date_min else "",
            date_max            = str(row.date_max)[:10] if row.date_max else "",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# GET /segments
# ---------------------------------------------------------------------------

@router.get("/segments", response_model=SegmentsResponse)
def get_segments(db: Session = Depends(get_db)):
    """
    Returns K-Means cluster summary.
    Requires ml/cluster.py to have been run (customers.segment_label populated).
    Falls back gracefully if clustering hasn't run yet.
    """
    try:
        rows = db.execute(text("""
            SELECT
                c.segment_id,
                c.segment_label,
                COUNT(c.customer_id)             AS customer_count,
                ROUND(AVG(c.recency_days), 1)    AS avg_recency_days,
                ROUND(AVG(c.total_spent),  2)    AS avg_total_spent,
                ROUND(AVG(c.num_invoices), 2)    AS avg_num_invoices,
                ROUND(SUM(c.total_spent),  2)    AS total_revenue
            FROM customers c
            WHERE c.segment_id IS NOT NULL
            GROUP BY c.segment_id, c.segment_label
            ORDER BY c.segment_id
        """)).fetchall()

        if not rows:
            raise HTTPException(
                status_code=404,
                detail="No segment data found. Run ml/cluster.py first."
            )

        segments = [
            SegmentItem(
                segment_id       = int(r.segment_id),
                segment_label    = r.segment_label,
                customer_count   = int(r.customer_count),
                avg_recency_days = float(r.avg_recency_days or 0),
                avg_total_spent  = float(r.avg_total_spent  or 0),
                avg_num_invoices = float(r.avg_num_invoices or 0),
                total_revenue    = float(r.total_revenue    or 0),
            )
            for r in rows
        ]
        return SegmentsResponse(segments=segments)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# GET /adoption
# ---------------------------------------------------------------------------

@router.get("/adoption", response_model=AdoptionResponse)
def get_adoption(
    segment: str = None,   # optional filter — exact segment_label
    db: Session = Depends(get_db)
):
    """
    Returns monthly revenue time-series.
    - No segment param → aggregate across all customers with a segment label
    - ?segment=Champions → only that segment

    Requires ml/cluster.py to have run.
    Falls back to aggregate-only if segments aren't populated.
    """
    try:
        if segment:
            rows = db.execute(text("""
                SELECT
                    DATE_FORMAT(t.invoice_date, '%Y-%m')         AS month,
                    c.segment_label,
                    ROUND(SUM(t.quantity * t.unit_price), 2)     AS revenue,
                    COUNT(DISTINCT t.customer_id)                AS active_customers
                FROM transactions t
                JOIN customers c ON t.customer_id = c.customer_id
                WHERE t.quantity > 0
                  AND t.unit_price > 0
                  AND c.segment_label = :seg
                GROUP BY month, c.segment_label
                ORDER BY month
            """), {"seg": segment}).fetchall()
        else:
            rows = db.execute(text("""
                SELECT
                    DATE_FORMAT(t.invoice_date, '%Y-%m')         AS month,
                    c.segment_label,
                    ROUND(SUM(t.quantity * t.unit_price), 2)     AS revenue,
                    COUNT(DISTINCT t.customer_id)                AS active_customers
                FROM transactions t
                JOIN customers c ON t.customer_id = c.customer_id
                WHERE t.quantity > 0
                  AND t.unit_price > 0
                  AND c.segment_label IS NOT NULL
                GROUP BY month, c.segment_label
                ORDER BY month, c.segment_label
            """)).fetchall()

        if not rows:
            # Fallback: aggregate without segments
            rows = db.execute(text("""
                SELECT
                    DATE_FORMAT(invoice_date, '%Y-%m')           AS month,
                    NULL                                          AS segment_label,
                    ROUND(SUM(quantity * unit_price), 2)          AS revenue,
                    COUNT(DISTINCT customer_id)                   AS active_customers
                FROM transactions
                WHERE quantity > 0 AND unit_price > 0
                GROUP BY month
                ORDER BY month
            """)).fetchall()

        data = [
            AdoptionPoint(
                month            = r.month,
                segment_label    = r.segment_label,
                revenue          = float(r.revenue or 0),
                active_customers = int(r.active_customers or 0),
            )
            for r in rows
        ]
        return AdoptionResponse(data=data)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# GET /churn
# ---------------------------------------------------------------------------

class ChurnCustomer(BaseModel):
    customer_id: int
    country: str
    recency_days: Optional[int]
    total_spent: float
    num_invoices: int
    segment_label: Optional[str]


@router.get("/churn", response_model=List[ChurnCustomer])
def get_churn(db: Session = Depends(get_db)):
    """
    Returns customer-level data for the churn scatter plot.
    Used by the Dash dashboard — recency vs monetary, coloured by segment.
    """
    try:
        rows = db.execute(text("""
            SELECT
                customer_id,
                country,
                recency_days,
                ROUND(total_spent, 2) AS total_spent,
                num_invoices,
                segment_label
            FROM customers
            WHERE customer_id IS NOT NULL
            ORDER BY recency_days DESC
            LIMIT 5000
        """)).fetchall()

        return [
            ChurnCustomer(
                customer_id   = int(r.customer_id),
                country       = r.country,
                recency_days  = r.recency_days,
                total_spent   = float(r.total_spent or 0),
                num_invoices  = int(r.num_invoices or 0),
                segment_label = r.segment_label,
            )
            for r in rows
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
