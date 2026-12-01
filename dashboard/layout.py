"""
dashboard/layout.py
===================
Defines the static HTML/Dash layout. No callbacks here.
All IDs referenced in callbacks.py are defined here.
"""

from dash import dcc, html
import dash_bootstrap_components as dbc   # installed via: pip install dash-bootstrap-components


SEGMENT_OPTIONS = [
    {"label": "All Segments", "value": "ALL"},
    {"label": "Champions",    "value": "Champions"},
    {"label": "Promising",    "value": "Promising"},
    {"label": "At Risk",      "value": "At Risk"},
    {"label": "Hibernating",  "value": "Hibernating"},
]

COUNTRY_OPTIONS_PLACEHOLDER = [{"label": "All Countries", "value": "ALL"}]


# ---------------------------------------------------------------------------
# KPI card builder
# ---------------------------------------------------------------------------

def kpi_card(title: str, value_id: str, icon: str, color: str) -> dbc.Card:
    return dbc.Card(
        dbc.CardBody([
            html.Div([
                html.Span(icon, style={"fontSize": "28px"}),
                html.Div([
                    html.P(title, className="text-muted mb-0",
                           style={"fontSize": "12px", "fontWeight": "600", "textTransform": "uppercase"}),
                    html.H4(id=value_id, children="—",
                            style={"fontWeight": "700", "color": color}),
                ], style={"marginLeft": "12px"}),
            ], style={"display": "flex", "alignItems": "center"}),
        ]),
        className="shadow-sm",
        style={"borderRadius": "12px", "border": f"1px solid {color}20"},
    )


# ---------------------------------------------------------------------------
# Main layout
# ---------------------------------------------------------------------------

def create_layout() -> html.Div:
    return html.Div([

        # ── Header ──────────────────────────────────────────────────────────
        html.Div([
            html.H2("Market Research Intelligence Dashboard",
                    style={"color": "#2c3e50", "fontWeight": "700", "margin": "0"}),
            html.P("UCI Online Retail · Customer Segmentation & Adoption Analysis",
                   style={"color": "#7f8c8d", "margin": "4px 0 0 0", "fontSize": "14px"}),
        ], style={
            "background": "white",
            "padding": "20px 32px",
            "borderBottom": "1px solid #ecf0f1",
            "boxShadow": "0 2px 8px rgba(0,0,0,0.05)",
        }),

        # ── Body ─────────────────────────────────────────────────────────────
        html.Div([

            # ── KPI Cards ──────────────────────────────────────────────────
            dbc.Row([
                dbc.Col(kpi_card("Total Revenue",       "kpi-revenue",      "💷", "#27ae60"), md=3),
                dbc.Col(kpi_card("Active Customers",    "kpi-customers",    "👥", "#2980b9"), md=3),
                dbc.Col(kpi_card("Total Transactions",  "kpi-transactions", "🧾", "#8e44ad"), md=3),
                dbc.Col(kpi_card("Top Country",         "kpi-top-country",  "🌍", "#e67e22"), md=3),
            ], className="mb-4"),

            # ── Filters ────────────────────────────────────────────────────
            dbc.Card([
                dbc.CardBody([
                    dbc.Row([
                        dbc.Col([
                            html.Label("Segment Filter", className="fw-semibold",
                                       style={"fontSize": "13px"}),
                            dcc.Dropdown(
                                id="filter-segment",
                                options=SEGMENT_OPTIONS,
                                value="ALL",
                                clearable=False,
                                style={"fontSize": "13px"},
                            ),
                        ], md=4),
                        dbc.Col([
                            html.Label("Country Filter", className="fw-semibold",
                                       style={"fontSize": "13px"}),
                            dcc.Dropdown(
                                id="filter-country",
                                options=COUNTRY_OPTIONS_PLACEHOLDER,
                                value="ALL",
                                clearable=False,
                                style={"fontSize": "13px"},
                            ),
                        ], md=4),
                        dbc.Col([
                            html.Label("Date Range", className="fw-semibold",
                                       style={"fontSize": "13px"}),
                            dcc.DatePickerRange(
                                id="filter-date",
                                display_format="YYYY-MM-DD",
                                style={"fontSize": "13px"},
                            ),
                        ], md=4),
                    ]),
                ]),
            ], className="mb-4 shadow-sm", style={"borderRadius": "12px"}),

            # ── Charts row 1: Adoption + Segment Bar ───────────────────────
            dbc.Row([
                dbc.Col([
                    dbc.Card([
                        dbc.CardBody([
                            dcc.Loading(
                                dcc.Graph(id="chart-adoption",
                                          style={"height": "380px"},
                                          config={"displayModeBar": False}),
                                type="circle",
                            )
                        ])
                    ], className="shadow-sm", style={"borderRadius": "12px"}),
                ], md=8),

                dbc.Col([
                    dbc.Card([
                        dbc.CardBody([
                            dcc.Loading(
                                dcc.Graph(id="chart-segment-bar",
                                          style={"height": "380px"},
                                          config={"displayModeBar": False}),
                                type="circle",
                            )
                        ])
                    ], className="shadow-sm", style={"borderRadius": "12px"}),
                ], md=4),
            ], className="mb-4"),

            # ── Charts row 2: Churn Scatter ────────────────────────────────
            dbc.Row([
                dbc.Col([
                    dbc.Card([
                        dbc.CardBody([
                            dcc.Loading(
                                dcc.Graph(id="chart-churn-scatter",
                                          style={"height": "400px"},
                                          config={"displayModeBar": True,
                                                  "modeBarButtonsToRemove": ["select2d", "lasso2d"]}),
                                type="circle",
                            )
                        ])
                    ], className="shadow-sm", style={"borderRadius": "12px"}),
                ], md=12),
            ], className="mb-4"),

            # ── Hidden store for API data ──────────────────────────────────
            dcc.Store(id="store-summary"),
            dcc.Store(id="store-segments"),
            dcc.Store(id="store-adoption"),
            dcc.Store(id="store-customers"),

            # ── Interval for initial load ──────────────────────────────────
            dcc.Interval(id="load-interval", interval=500, max_intervals=1),

        ], style={"padding": "24px 32px", "backgroundColor": "#f8f9fa", "minHeight": "calc(100vh - 80px)"}),

    ], style={"fontFamily": "'Inter', 'Segoe UI', sans-serif"})
