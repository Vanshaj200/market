# Market Research Intelligence Dashboard

Portfolio-grade analytics dashboard built on the UCI Online Retail dataset (~541k transactions). Applies K-Means customer segmentation, surfaces product adoption curves, and exposes a Plotly Dash frontend backed by a FastAPI REST API and MySQL.

---

## Stack

| Layer        | Technology                        |
|--------------|-----------------------------------|
| Dataset      | UCI Online Retail (online_retail.xlsx) |
| Database     | MySQL 8+                          |
| Language     | Python 3.11+                      |
| Backend API  | FastAPI + Uvicorn                 |
| ML           | scikit-learn (K-Means, k=4)       |
| Data layer   | Pandas, SQLAlchemy                |
| Dashboard    | Plotly Dash + Dash Bootstrap      |
| EDA          | Jupyter Notebook                  |

---

## Repo Structure

```
market-research-dashboard/
├── data/                   # online_retail.xlsx (auto-downloaded)
├── db/
│   ├── schema.sql          # CREATE DATABASE + tables
│   └── queries.sql         # Analytics SQL (CASE WHEN, window functions)
├── etl/
│   └── load_data.py        # Download → clean → MySQL insert
├── ml/
│   ├── features.py         # RFM feature engineering
│   └── cluster.py          # K-Means training + persona assignment
├── api/
│   ├── main.py             # FastAPI app + DB engine
│   ├── routes.py           # /summary /segments /adoption /churn
│   └── schemas.py          # Pydantic models
├── dashboard/
│   ├── app.py              # Dash entry point
│   ├── layout.py           # Static layout + KPI cards
│   ├── charts.py           # Plotly figure builders
│   └── callbacks.py        # Filter → chart wiring
├── notebooks/
│   └── exploration.ipynb   # Full EDA
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Setup

### 1. Clone + create virtual environment

```cmd
git clone <your-repo-url>
cd market-research-dashboard

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install --upgrade pip
pip install -r requirements.txt
pip install dash-bootstrap-components
```

### 2. Configure environment

```cmd
copy .env.example .env
```

Edit `.env`:

```
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DB=retail_db
```

### 3. Create MySQL schema

Requires MySQL 8+ running locally.

```cmd
mysql -u root -p < db\schema.sql
```

Verify:

```cmd
mysql -u root -p -e "USE retail_db; SHOW TABLES;"
```

Expected: `customers` and `transactions` listed.

### 4. Run ETL (downloads dataset + loads MySQL)

```cmd
python etl\load_data.py
```

- Downloads `online_retail.xlsx` (~23 MB) from UCI if not present in `data/`
- Cleans and inserts ~400–541k rows into `transactions`
- Builds the `customers` aggregate table

Verify:

```cmd
mysql -u root -p -e "USE retail_db; SELECT COUNT(*) FROM transactions;"
```

Expected: `400000`–`541909`.

### 5. EDA notebook (optional but recommended)

```cmd
jupyter notebook notebooks\exploration.ipynb
```

Run all cells. Covers: null analysis, distributions, outlier detection, RFM distributions, correlation heatmap.

### 6. Run ML clustering

```cmd
python ml\cluster.py
```

- Builds RFM features from MySQL
- Fits K-Means (k=4)
- Assigns persona labels: Champions, Promising, At Risk, Hibernating
- Writes `segment_id` and `segment_label` back to `customers` table
- Saves model to `ml/kmeans_model.pkl`

Verify:

```cmd
mysql -u root -p -e "USE retail_db; SELECT segment_label, COUNT(*) FROM customers GROUP BY segment_label;"
```

### 7. Start FastAPI

```cmd
uvicorn api.main:app --reload --port 8000
```

Test endpoints:
- http://localhost:8000/docs  ← Swagger UI
- http://localhost:8000/health
- http://localhost:8000/summary
- http://localhost:8000/segments
- http://localhost:8000/adoption
- http://localhost:8000/churn

### 8. Start Dash dashboard

In a **second terminal** (keep FastAPI running):

```cmd
venv\Scripts\activate
python dashboard\app.py
```

Open: http://localhost:8050

---

## Run with Docker

Needs Docker Desktop. Add `DB_PASSWORD` and `DB_ROOT_PASSWORD` to `.env` (any strong values), then:

```cmd
docker compose up -d --build
docker compose run --rm seed
```

Open http://localhost:8050. The `seed` step is for the first run: it recreates the tables and reloads the data.
`docker compose down` stops the stack and keeps the data; add `-v` to delete it.

---

## Deploy to AWS with Terraform

The code in `terraform/` creates billable resources (load balancer, RDS, Fargate, public IPs).
Run `terraform destroy` when you no longer need them.

```
your IP -> load balancer :80 -> dashboard :8050 -> API (localhost) -> RDS MySQL :3306
           public subnets                                            private subnets
```

1. `cd terraform`, copy `terraform.tfvars.example` to `terraform.tfvars` and set your IP.
2. `terraform init`, then `terraform apply -var desired_count=0`.
3. Log Docker in to the registry, then build and push the image to the `ecr_repository_url` output with tag `v1`.
4. Run the command in the `seed_command` output and wait for the task to finish.
5. `terraform apply` to start the dashboard, then open `dashboard_url`.

To remove it: `terraform apply -var deletion_protection=false -var desired_count=0`, delete the images
in the registry, then `terraform destroy -var deletion_protection=false`.

### Security controls

| Control | Where |
|---------|-------|
| Database in private subnets with no internet route and no public address | `network.tf`, `database.tf` |
| Security groups allow only the path shown above | `security.tf` |
| Dashboard reachable only from `allowed_cidr`; `/0` is rejected | `variables.tf` |
| Encrypted storage and TLS-only database connections | `database.tf` |
| Database password generated and held in Secrets Manager | `database.tf` |
| IAM roles limited to specific resources | `security.tf`, `compute.tf` |
| Image scanning and fixed image tags | `compute.tf` |
| VPC flow logs | `security.tf` |
| Terraform, Dockerfile, workflow and secret scans on pull requests | `.github/workflows/security.yml` |

### Known limits

- The dashboard is served over HTTP and has no login. HTTPS needs a domain and certificate.
- Some scanner checks are skipped on purpose (cost or no domain); each `checkov:skip` comment gives the reason.
- The app connects as the database administrator; a separate limited user is still to be added.
- RDS rotates the password on a schedule. Redeploy the service afterwards so tasks read the new one.

---

## API Endpoints

| Method | Endpoint     | Description                                      |
|--------|--------------|--------------------------------------------------|
| GET    | /health      | Liveness + DB connectivity check                |
| GET    | /summary     | Total revenue, customers, transactions, top country |
| GET    | /segments    | K-Means cluster summary with persona labels     |
| GET    | /adoption    | Monthly revenue by segment (optional ?segment=) |
| GET    | /churn       | Customer recency vs monetary for scatter plot   |

---

## Dashboard Panels

| Panel                  | Chart Type | Filters                    |
|------------------------|------------|----------------------------|
| KPI Cards              | Cards      | —                          |
| Product Adoption Curve | Line chart | Segment, Date range        |
| Segment Distribution   | Bar chart  | —                          |
| Churn Signal           | Scatter    | Segment, Country           |

---

## ML Details

**Algorithm:** K-Means (scikit-learn), k=4  
**Features:** Recency (days since last purchase), Frequency (unique invoices), Monetary (total spend £)  
**Preprocessing:** log(1 + x), then StandardScaler  
**Persona assignment:** each cluster's median recency and spend compared with the median of all customers

| Persona     | Bought recently | Spend above median | Description                          |
|-------------|-----------------|--------------------|--------------------------------------|
| Champions   | Yes             | Yes                | Best customers                       |
| Promising   | Yes             | No                 | Active, still spending little        |
| At Risk     | No              | Yes                | Worth re-engaging before they lapse  |
| Hibernating | No              | No                 | Inactive, low value                  |

**Why the log step:** frequency and spend are heavily skewed (skew of about 12 and 19). Clustering the raw values gave a higher silhouette score (0.62 against 0.34) mainly by isolating a few very large buyers, and left 3,054 of 4,338 customers in one group. The log step trades that score for four groups of usable size.

---

## Run Order (summary)

```
1. mysql -u root -p < db\schema.sql
2. python etl\load_data.py
3. python ml\cluster.py
4. uvicorn api.main:app --reload --port 8000        [terminal 1]
5. python dashboard\app.py                          [terminal 2]
```
