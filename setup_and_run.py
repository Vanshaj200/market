"""
setup_and_run.py
================
Runs the full pipeline end-to-end:

  Step 2 -- Create MySQL schema   (db/schema.sql)
  Step 3 -- ETL                   (etl/load_data.py)
  Step 4 -- ML clustering         (ml/cluster.py)
  Step 5 -- FastAPI server        (uvicorn, background)
  Step 6 -- Dash dashboard        (dashboard/app.py, foreground)

Run from the project root with venv activated:
    python setup_and_run.py

Ctrl+C stops both servers.
"""

import os
import sys
import time
import signal
import subprocess
import urllib.parse
from pathlib import Path

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

PYTHON      = sys.executable          # same venv interpreter
API_URL     = "http://127.0.0.1:8000/health"
API_PORT    = 8000
DASH_PORT   = 8050

# ---------------------------------------------------------------------------
# Colour helpers (Windows cmd supports ANSI in modern Windows 10+)
# ---------------------------------------------------------------------------
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def ok(msg):    print(f"{GREEN}[OK]{RESET}  {msg}")
def info(msg):  print(f"{YELLOW}[..]{RESET}  {msg}")
def err(msg):   print(f"{RED}[ERR]{RESET} {msg}")
def banner(msg):print(f"\n{BOLD}{'='*60}\n  {msg}\n{'='*60}{RESET}")


# ---------------------------------------------------------------------------
# Step 2 -- Apply schema via PyMySQL (avoids mysql CLI + password quoting issues)
# ---------------------------------------------------------------------------

def step2_schema():
    banner("Step 2 -- MySQL Schema")
    import pymysql

    host   = os.getenv("MYSQL_HOST", "localhost")
    port   = int(os.getenv("MYSQL_PORT", "3306"))
    user   = os.getenv("MYSQL_USER", "root")
    pw     = os.getenv("MYSQL_PASSWORD", "")
    db     = os.getenv("MYSQL_DB", "retail_db")

    sql_path = ROOT / "db" / "schema.sql"
    sql_text = sql_path.read_text(encoding="utf-8")

    info(f"Connecting to MySQL at {host}:{port} ...")
    try:
        # Connect WITHOUT a database first so CREATE DATABASE can run
        conn = pymysql.connect(
            host=host, port=port, user=user, password=pw,
            charset="utf8mb4", autocommit=True,
        )
    except Exception as e:
        err(f"Cannot connect to MySQL: {e}")
        err("Make sure MySQL is running and .env credentials are correct.")
        sys.exit(1)

    cursor = conn.cursor()

    # Step 1: ensure the database exists
    try:
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db}` "
            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cursor.execute(f"USE `{db}`")
        ok(f"Database '{db}' ready.")
    except Exception as e:
        err(f"Could not create/select database '{db}': {e}")
        sys.exit(1)

    # Step 2: strip all SQL comment lines, then split on ';' to get clean DDL
    # This avoids multi-line comment blocks being treated as statements.
    stripped_lines = [
        line for line in sql_text.splitlines()
        if not line.strip().startswith("--")
    ]
    stripped_sql = "\n".join(stripped_lines)

    statements = [
        s.strip() for s in stripped_sql.split(";")
        if s.strip()
        and not s.strip().lower().startswith("create database")
        and not s.strip().lower().startswith("use ")
    ]

    executed = 0
    for stmt in statements:
        try:
            cursor.execute(stmt)
            executed += 1
        except Exception as e:
            if "already exists" in str(e).lower():
                pass
            else:
                err(f"SQL error: {e}\nStatement: {stmt[:120]}")

    cursor.close()
    conn.close()
    ok(f"Schema applied ({executed} statements executed).")


# ---------------------------------------------------------------------------
# Step 3 -- ETL
# ---------------------------------------------------------------------------

def step3_etl():
    banner("Step 3 -- ETL Pipeline")
    info("Running etl/load_data.py ...  (this can take 2-5 minutes)")
    result = subprocess.run(
        [PYTHON, str(ROOT / "etl" / "load_data.py")],
        cwd=ROOT,
    )
    if result.returncode != 0:
        err("ETL failed. Check output above.")
        sys.exit(1)
    ok("ETL complete.")


# ---------------------------------------------------------------------------
# Step 4 -- ML Clustering
# ---------------------------------------------------------------------------

def step4_cluster():
    banner("Step 4 -- K-Means Clustering")
    info("Running ml/cluster.py ...")
    result = subprocess.run(
        [PYTHON, str(ROOT / "ml" / "cluster.py")],
        cwd=ROOT,
    )
    if result.returncode != 0:
        err("Clustering failed. Check output above.")
        sys.exit(1)
    ok("Clustering complete.")


# ---------------------------------------------------------------------------
# Step 5 -- FastAPI (background subprocess)
# ---------------------------------------------------------------------------

def step5_api():
    banner("Step 5 -- Starting FastAPI Server")
    info(f"Launching uvicorn on port {API_PORT} ...")

    proc = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "api.main:app",
         "--host", "127.0.0.1",
         "--port", str(API_PORT),
         "--reload"],
        cwd=ROOT,
    )

    # Wait up to 30s for the health endpoint to respond
    info("Waiting for API to be ready ...")
    for attempt in range(30):
        time.sleep(1)
        try:
            r = requests.get(API_URL, timeout=2)
            if r.status_code == 200:
                ok(f"API ready at http://127.0.0.1:{API_PORT}")
                ok(f"Swagger docs -> http://127.0.0.1:{API_PORT}/docs")
                return proc
        except requests.ConnectionError:
            pass
        print(f"\r       attempt {attempt + 1}/30 ...", end="", flush=True)

    print()
    err("API did not start within 30s. Check for port conflicts or import errors.")
    proc.terminate()
    sys.exit(1)


# ---------------------------------------------------------------------------
# Step 6 -- Dash Dashboard (foreground -- blocks until Ctrl+C)
# ---------------------------------------------------------------------------

def step6_dashboard(api_proc):
    banner("Step 6 -- Starting Dash Dashboard")
    info(f"Launching dashboard on port {DASH_PORT} ...")
    print(f"\n  {BOLD}Open your browser -> http://127.0.0.1:{DASH_PORT}{RESET}\n")
    print(f"  Press {BOLD}Ctrl+C{RESET} to stop both servers.\n")

    dash_proc = subprocess.Popen(
        [PYTHON, str(ROOT / "dashboard" / "app.py")],
        cwd=ROOT,
    )

    # Keep running until Ctrl+C
    try:
        dash_proc.wait()
    except KeyboardInterrupt:
        print(f"\n\n{YELLOW}Shutting down ...{RESET}")
    finally:
        dash_proc.terminate()
        api_proc.terminate()
        ok("Both servers stopped.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"\n{BOLD}Market Research Intelligence Dashboard -- Full Setup{RESET}")
    print(f"Python: {PYTHON}\nRoot:   {ROOT}\n")

    step2_schema()
    step3_etl()
    step4_cluster()
    api_proc = step5_api()
    step6_dashboard(api_proc)
