"""
dashboard/callbacks.py
======================
Wires all Dash callbacks:
  1. On load interval → fetch all data from FastAPI → populate stores
  2. Stores + filter changes → update KPI cards + 3 charts simultaneously
  3. On store-summary load → populate country dropdown dynamically
"""

import os
import requests
from dash import Input, Output, State, callback, no_update
from dashboard.charts import adoption_line_chart, segment_bar_chart, churn_scatter

# In production (Railway), set API_BASE to your FastAPI service URL.
# Locally it defaults to localhost:8000.
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


# ---------------------------------------------------------------------------
# Helper: safe API call
# ---------------------------------------------------------------------------

def _get(endpoint: str, params: dict = None):
    try:
        r = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 1. Initial data load — fires once on page load
# ---------------------------------------------------------------------------

def register_callbacks(app):

    @app.callback(
        Output("store-summary",   "data"),
        Output("store-segments",  "data"),
        Output("store-adoption",  "data"),
        Output("store-customers", "data"),
        Input("load-interval", "n_intervals"),
        prevent_initial_call=False,
    )
    def load_initial_data(_n):
        summary   = _get("/summary")
        segments  = _get("/segments")
        adoption  = _get("/adoption")

        # Customer data for churn scatter — pull from customers table via API fallback
        # (we reuse /segments data and /adoption; churn pulls directly below)
        customers = _get("/churn")   # defined in routes_extra (see app.py comment)

        return summary, segments, adoption, customers


    # -----------------------------------------------------------------------
    # 2. KPI Cards
    # -----------------------------------------------------------------------

    @app.callback(
        Output("kpi-revenue",       "children"),
        Output("kpi-customers",     "children"),
        Output("kpi-transactions",  "children"),
        Output("kpi-top-country",   "children"),
        Input("store-summary", "data"),
    )
    def update_kpis(summary):
        if not summary:
            return "—", "—", "—", "—"

        revenue = summary.get("total_revenue", 0)
        if revenue >= 1_000_000:
            rev_str = f"£{revenue/1_000_000:.2f}M"
        elif revenue >= 1_000:
            rev_str = f"£{revenue/1_000:.1f}K"
        else:
            rev_str = f"£{revenue:.2f}"

        customers    = f"{summary.get('total_customers', 0):,}"
        transactions = f"{summary.get('total_transactions', 0):,}"
        top_country  = summary.get("top_country", "N/A")

        return rev_str, customers, transactions, top_country


    # -----------------------------------------------------------------------
    # 3. Adoption chart (filtered by segment + date)
    # -----------------------------------------------------------------------

    @app.callback(
        Output("chart-adoption", "figure"),
        Input("store-adoption",  "data"),
        Input("filter-segment",  "value"),
        Input("filter-date",     "start_date"),
        Input("filter-date",     "end_date"),
    )
    def update_adoption_chart(adoption_data, segment, start_date, end_date):
        if not adoption_data:
            return adoption_line_chart([])

        points = adoption_data.get("data", [])

        # Filter by segment
        if segment and segment != "ALL":
            points = [p for p in points if p.get("segment_label") == segment]

        # Filter by date
        if start_date:
            points = [p for p in points if p.get("month", "") >= start_date[:7]]
        if end_date:
            points = [p for p in points if p.get("month", "") <= end_date[:7]]

        return adoption_line_chart(points)


    # -----------------------------------------------------------------------
    # 4. Segment bar chart
    # -----------------------------------------------------------------------

    @app.callback(
        Output("chart-segment-bar", "figure"),
        Input("store-segments", "data"),
    )
    def update_segment_bar(segments_data):
        if not segments_data:
            return segment_bar_chart([])
        return segment_bar_chart(segments_data.get("segments", []))


    # -----------------------------------------------------------------------
    # 5. Churn scatter (filtered by segment + country)
    # -----------------------------------------------------------------------

    @app.callback(
        Output("chart-churn-scatter", "figure"),
        Input("store-customers",  "data"),
        Input("filter-segment",   "value"),
        Input("filter-country",   "value"),
    )
    def update_churn_scatter(customers_data, segment, country):
        if not customers_data:
            return churn_scatter([])

        rows = customers_data if isinstance(customers_data, list) else []

        if segment and segment != "ALL":
            rows = [r for r in rows if r.get("segment_label") == segment]
        if country and country != "ALL":
            rows = [r for r in rows if r.get("country") == country]

        return churn_scatter(rows)


    # -----------------------------------------------------------------------
    # 6. Populate country dropdown from summary data
    # -----------------------------------------------------------------------

    @app.callback(
        Output("filter-country", "options"),
        Input("store-customers", "data"),
    )
    def populate_country_dropdown(customers_data):
        if not customers_data or not isinstance(customers_data, list):
            return [{"label": "All Countries", "value": "ALL"}]

        countries = sorted({r["country"] for r in customers_data if r.get("country")})
        options   = [{"label": "All Countries", "value": "ALL"}]
        options  += [{"label": c, "value": c} for c in countries]
        return options
