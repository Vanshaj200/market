"""
dashboard/app.py
================
Dash application entry point.

Run (from project root):
    python dashboard/app.py

Prerequisites:
  - FastAPI server must be running: uvicorn api.main:app --reload --port 8000
  - ETL must have run:              python etl/load_data.py
  - ML must have run:               python ml/cluster.py

Dashboard opens at: http://localhost:8050
"""

import os
import sys
import urllib.parse
from pathlib import Path

# Ensure project root is on sys.path so package imports work as subprocess
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import requests
from dash import Dash
from dotenv import load_dotenv
import dash_bootstrap_components as dbc
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from dashboard.layout import create_layout
from dashboard.callbacks import register_callbacks

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# ---------------------------------------------------------------------------
# We add a /churn endpoint inline here (avoids modifying routes.py mid-build)
# This pulls customer data for the scatter plot.
# ---------------------------------------------------------------------------
# NOTE: The /churn route is registered via a FastAPI workaround:
# the Dash app calls the FastAPI /churn endpoint.
# Add the route below to api/routes.py (already done in routes.py final version).

# ---------------------------------------------------------------------------
# Dash app
# ---------------------------------------------------------------------------

app = Dash(
    __name__,
    external_stylesheets=[
        dbc.themes.BOOTSTRAP,
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap",
    ],
    title="Market Research Dashboard",
    suppress_callback_exceptions=True,
)

# Expose the underlying Flask server so gunicorn can serve it in production:
#   gunicorn dashboard.app:server
server = app.server

app.layout = create_layout()
register_callbacks(app)


# ---------------------------------------------------------------------------
# Dev server
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8050))
    app.run(debug=False, port=port, host="0.0.0.0")
