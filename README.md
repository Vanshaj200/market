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
- Assigns persona labels: Champions, Loyal, At Risk, Hibernating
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
**Preprocessing:** StandardScaler  
**Persona assignment:** Derived from centroid positions (composite RFM score), not hard-coded cluster indices

| Persona     | Recency | Frequency | Monetary | Description               |
|-------------|---------|-----------|----------|---------------------------|
| Champions   | Low     | High      | High     | Best customers            |
| Loyal       | Low     | High      | Moderate | Reliable repeat buyers    |
| At Risk     | High    | Moderate  | High     | Were good, going dormant  |
| Hibernating | High    | Low       | Low      | Inactive, low value       |

---

## Run Order (summary)

```
1. mysql -u root -p < db\schema.sql
2. python etl\load_data.py
3. python ml\cluster.py
4. uvicorn api.main:app --reload --port 8000        [terminal 1]
5. python dashboard\app.py                          [terminal 2]
```
