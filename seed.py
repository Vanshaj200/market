"""
seed.py
=======
Railway one-time data seeder.
Runs: schema creation -> ETL -> ML clustering -> exits.
Does NOT start any servers.

Usage (Railway shell or CLI):
    python seed.py
"""

import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable

GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def ok(msg):   print(f"{GREEN}[OK]{RESET}  {msg}", flush=True)
def info(msg): print(f"{YELLOW}[..]{RESET}  {msg}", flush=True)
def err(msg):  print(f"{RED}[ERR]{RESET} {msg}", flush=True)
def banner(msg): print(f"\n{BOLD}{'='*60}\n  {msg}\n{'='*60}{RESET}", flush=True)


# ---------------------------------------------------------------------------
# Step 1 -- Apply MySQL Schema
# ---------------------------------------------------------------------------
def step_schema():
    banner("Step 1 -- MySQL Schema")
    import os, pymysql, urllib.parse
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")

    host   = os.getenv("MYSQL_HOST", "localhost")
    port   = int(os.getenv("MYSQL_PORT", "3306"))
    user   = os.getenv("MYSQL_USER", "root")
    pw     = os.getenv("MYSQL_PASSWORD", "")
    db     = os.getenv("MYSQL_DB", "retail_db")

    ssl_ca = os.getenv("MYSQL_SSL_CA")

    info(f"Connecting to MySQL at {host}:{port} ...")
    try:
        conn = pymysql.connect(
            host=host, port=port, user=user, password=pw,
            charset="utf8mb4", autocommit=True,
            ssl={"ca": ssl_ca} if ssl_ca else None,
        )
    except Exception as e:
        err(f"Cannot connect to MySQL: {e}")
        sys.exit(1)

    cursor = conn.cursor()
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

    sql_text = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    stripped = "\n".join(
        l for l in sql_text.splitlines()
        if not l.strip().startswith("--")
    )
    statements = [
        s.strip() for s in stripped.split(";")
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
                err(f"SQL error: {e}")

    cursor.close()
    conn.close()
    ok(f"Schema applied ({executed} statements executed).")


# ---------------------------------------------------------------------------
# Step 2 -- ETL
# ---------------------------------------------------------------------------
def step_etl():
    banner("Step 2 -- ETL Pipeline")
    info("Running etl/load_data.py ... (this takes 3-5 minutes on first run)")
    result = subprocess.run(
        [PYTHON, str(ROOT / "etl" / "load_data.py")],
        cwd=ROOT,
    )
    if result.returncode != 0:
        err("ETL failed. Check output above.")
        sys.exit(1)
    ok("ETL complete.")


# ---------------------------------------------------------------------------
# Step 3 -- ML Clustering
# ---------------------------------------------------------------------------
def step_cluster():
    banner("Step 3 -- K-Means Clustering")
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
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(f"\n{BOLD}Market Analysis -- Railway DB Seeder{RESET}")
    print(f"Python : {PYTHON}")
    print(f"Root   : {ROOT}\n")

    step_schema()
    step_etl()
    step_cluster()

    print(f"\n{GREEN}{BOLD}All done! Database seeded successfully.{RESET}")
    print("Your Railway services will now serve live data.")
