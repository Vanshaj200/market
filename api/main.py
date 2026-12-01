"""
api/main.py
===========
FastAPI application entry point.

Run:
    uvicorn api.main:app --reload --port 8000

Docs:
    http://localhost:8000/docs
"""

import os
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------

def _build_engine():
    host    = os.getenv("MYSQL_HOST", "localhost")
    port    = os.getenv("MYSQL_PORT", "3306")
    user    = os.getenv("MYSQL_USER", "root")
    raw_pw  = os.getenv("MYSQL_PASSWORD", "")
    db      = os.getenv("MYSQL_DB", "retail_db")
    password = urllib.parse.quote_plus(raw_pw)
    url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{db}?charset=utf8mb4"
    ssl_ca = os.getenv("MYSQL_SSL_CA")   # set in the cloud, where the database requires TLS
    connect_args = {"ssl": {"ca": ssl_ca}} if ssl_ca else {}
    return create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20,
                         connect_args=connect_args)


engine       = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency — yields a DB session and ensures it's closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Market Research Intelligence Dashboard API",
    description=(
        "REST API serving segment analytics, product adoption curves, "
        "and KPI summaries derived from the UCI Online Retail dataset."
    ),
    version="1.0.0",
)

# Allow Dash frontend — in prod set DASHBOARD_URL to your Railway Dash service URL
_dashboard_url = os.getenv("DASHBOARD_URL", "")
_origins = ["http://localhost:8050", "http://127.0.0.1:8050"]
if _dashboard_url:
    _origins.append(_dashboard_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health", tags=["health"])
def health():
    """Quick liveness probe — also verifies DB connectivity."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        return {"status": "error", "db": str(e)}


# ---------------------------------------------------------------------------
# Mount routes
# ---------------------------------------------------------------------------

from api.routes import router   # noqa: E402 — must come after app is defined
app.include_router(router, tags=["analytics"])
