"""
dashboard/charts.py
===================
Pure chart-builder functions. Each returns a Plotly Figure.
No Dash imports — keeps chart logic decoupled from callback wiring.
"""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd


SEGMENT_COLOR_MAP = {
    "Champions":  "#2ecc71",
    "Promising":  "#3498db",
    "At Risk":    "#e67e22",
    "Hibernating":"#e74c3c",
}

TEMPLATE = "plotly_white"


# ---------------------------------------------------------------------------
# 1. Adoption curve — line chart
# ---------------------------------------------------------------------------

def adoption_line_chart(adoption_data: list[dict]) -> go.Figure:
    """
    Monthly revenue broken out by segment.
    adoption_data: list of {month, segment_label, revenue, active_customers}
    """
    if not adoption_data:
        return _empty_figure("No adoption data — run ETL + ML pipeline first.")

    df = pd.DataFrame(adoption_data)
    df["month"] = pd.to_datetime(df["month"])

    if "segment_label" in df.columns and df["segment_label"].notna().any():
        fig = px.line(
            df,
            x="month",
            y="revenue",
            color="segment_label",
            markers=True,
            color_discrete_map=SEGMENT_COLOR_MAP,
            labels={"revenue": "Revenue (£)", "month": "Month", "segment_label": "Segment"},
            title="Product Adoption Curve — Monthly Revenue by Segment",
            template=TEMPLATE,
        )
    else:
        fig = px.line(
            df,
            x="month",
            y="revenue",
            markers=True,
            labels={"revenue": "Revenue (£)", "month": "Month"},
            title="Monthly Revenue",
            template=TEMPLATE,
        )

    fig.update_layout(
        hovermode="x unified",
        legend_title_text="Segment",
        xaxis_title="Month",
        yaxis_title="Revenue (£)",
        margin=dict(l=40, r=20, t=50, b=40),
    )
    fig.update_traces(line=dict(width=2.5))
    return fig


# ---------------------------------------------------------------------------
# 2. Segment distribution — bar chart
# ---------------------------------------------------------------------------

def segment_bar_chart(segments_data: list[dict]) -> go.Figure:
    """
    Customer count per segment.
    segments_data: list of {segment_label, customer_count, total_revenue, ...}
    """
    if not segments_data:
        return _empty_figure("No segment data — run ml/cluster.py first.")

    df = pd.DataFrame(segments_data)
    df = df.sort_values("customer_count", ascending=False)

    fig = px.bar(
        df,
        x="segment_label",
        y="customer_count",
        color="segment_label",
        color_discrete_map=SEGMENT_COLOR_MAP,
        text="customer_count",
        labels={"customer_count": "Customers", "segment_label": "Segment"},
        title="Customer Segment Distribution",
        template=TEMPLATE,
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(
        showlegend=False,
        xaxis_title="Segment",
        yaxis_title="Number of Customers",
        margin=dict(l=40, r=20, t=50, b=40),
    )
    return fig


# ---------------------------------------------------------------------------
# 3. Churn signal scatter — recency vs monetary
# ---------------------------------------------------------------------------

def churn_scatter(customers_data: list[dict]) -> go.Figure:
    """
    Scatter: recency_days (X) vs total_spent (Y), coloured by segment.
    High recency + high spend = at-risk customers worth re-engaging.
    customers_data: list of {customer_id, recency_days, total_spent, segment_label, ...}
    """
    if not customers_data:
        return _empty_figure("No customer data available.")

    df = pd.DataFrame(customers_data)

    # Cap outliers for visual clarity (99th percentile)
    r_cap = df["recency_days"].quantile(0.99)
    m_cap = df["total_spent"].quantile(0.99)
    df["recency_plot"]  = df["recency_days"].clip(upper=r_cap)
    df["monetary_plot"] = df["total_spent"].clip(upper=m_cap)

    color_col = "segment_label" if "segment_label" in df.columns else None

    fig = px.scatter(
        df,
        x="recency_plot",
        y="monetary_plot",
        color=color_col,
        color_discrete_map=SEGMENT_COLOR_MAP,
        opacity=0.65,
        hover_data=["customer_id", "recency_days", "total_spent"],
        labels={
            "recency_plot":  "Recency (days since last purchase)",
            "monetary_plot": "Total Spend (£)",
            "segment_label": "Segment",
        },
        title="Churn Signal — Recency vs Monetary Value",
        template=TEMPLATE,
    )
    fig.update_traces(marker=dict(size=5))
    fig.update_layout(
        legend_title_text="Segment",
        margin=dict(l=40, r=20, t=50, b=40),
    )

    # Median guide lines: top-right (older purchase, higher spend) is worth re-engaging
    x_mid = df["recency_plot"].median()
    y_mid = df["monetary_plot"].median()
    fig.add_shape(type="line", x0=x_mid, x1=x_mid, y0=0, y1=m_cap,
                  line=dict(color="grey", dash="dot", width=1))
    fig.add_shape(type="line", x0=0, x1=r_cap, y0=y_mid, y1=y_mid,
                  line=dict(color="grey", dash="dot", width=1))

    return fig


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _empty_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5, y=0.5,
        xref="paper", yref="paper",
        showarrow=False,
        font=dict(size=14, color="grey"),
    )
    fig.update_layout(
        xaxis_visible=False,
        yaxis_visible=False,
        template=TEMPLATE,
        margin=dict(l=20, r=20, t=40, b=20),
    )
    return fig
