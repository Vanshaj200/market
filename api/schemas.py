"""
api/schemas.py
==============
Pydantic models for FastAPI request/response validation.
"""

from typing import List, Optional
from pydantic import BaseModel


# ---------------------------------------------------------------------------
# /summary
# ---------------------------------------------------------------------------

class SummaryResponse(BaseModel):
    total_revenue: float
    total_customers: int
    total_transactions: int
    top_country: str
    top_country_revenue: float
    date_min: str
    date_max: str


# ---------------------------------------------------------------------------
# /segments
# ---------------------------------------------------------------------------

class SegmentItem(BaseModel):
    segment_id: int
    segment_label: str
    customer_count: int
    avg_recency_days: float
    avg_total_spent: float
    avg_num_invoices: float
    total_revenue: float


class SegmentsResponse(BaseModel):
    segments: List[SegmentItem]


# ---------------------------------------------------------------------------
# /adoption
# ---------------------------------------------------------------------------

class AdoptionPoint(BaseModel):
    month: str                      # "YYYY-MM"
    segment_label: Optional[str]    # None = aggregate (all segments)
    revenue: float
    active_customers: int


class AdoptionResponse(BaseModel):
    data: List[AdoptionPoint]
