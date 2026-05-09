-- ============================================================
-- Market Research Intelligence Dashboard — Analytics Queries
-- Run each block manually in MySQL Workbench or:
--   mysql -u root -p retail_db < db\queries.sql
-- ============================================================

USE retail_db;

-- ============================================================
-- Q1: CASE WHEN — Country revenue tier segmentation
-- Classifies each country into a revenue tier based on
-- total spend. Used in dashboard KPI breakdown.
-- ============================================================
SELECT
    country,
    ROUND(SUM(quantity * unit_price), 2)          AS total_revenue,
    COUNT(DISTINCT invoice_no)                     AS total_invoices,
    COUNT(DISTINCT customer_id)                    AS unique_customers,
    CASE
        WHEN SUM(quantity * unit_price) >= 1000000 THEN 'Tier 1 — Enterprise'
        WHEN SUM(quantity * unit_price) >= 100000  THEN 'Tier 2 — Major'
        WHEN SUM(quantity * unit_price) >= 10000   THEN 'Tier 3 — Mid-Market'
        ELSE                                            'Tier 4 — Emerging'
    END                                            AS revenue_tier
FROM transactions
WHERE quantity > 0           -- exclude returns/cancellations
  AND unit_price > 0
GROUP BY country
ORDER BY total_revenue DESC;


-- ============================================================
-- Q2: CASE WHEN — Customer spend tier segmentation
-- Labels each customer as High / Mid / Low value based on
-- lifetime total_spent. Seeds segment analysis before ML runs.
-- ============================================================
SELECT
    customer_id,
    country,
    ROUND(total_spent, 2)    AS total_spent,
    num_invoices,
    recency_days,
    CASE
        WHEN total_spent >= 5000  THEN 'High Value'
        WHEN total_spent >= 1000  THEN 'Mid Value'
        ELSE                           'Low Value'
    END                      AS spend_tier
FROM customers
ORDER BY total_spent DESC;


-- ============================================================
-- Q3: GROUP BY + HAVING — Top customers by revenue
-- Returns only customers with lifetime spend >= £1,000
-- and at least 3 distinct invoices (excludes one-off buyers).
-- ============================================================
SELECT
    c.customer_id,
    c.country,
    ROUND(c.total_spent, 2)   AS lifetime_revenue,
    c.num_invoices,
    c.recency_days
FROM customers c
WHERE c.customer_id IS NOT NULL
GROUP BY c.customer_id, c.country, c.total_spent, c.num_invoices, c.recency_days
HAVING c.total_spent >= 1000
   AND c.num_invoices >= 3
ORDER BY lifetime_revenue DESC
LIMIT 50;


-- ============================================================
-- Q4: Window function — ROW_NUMBER
-- Ranks customers by spend within each country.
-- Useful for country-level leaderboard on the dashboard.
-- ============================================================
SELECT
    customer_id,
    country,
    ROUND(total_spent, 2)                                       AS total_spent,
    ROW_NUMBER() OVER (
        PARTITION BY country
        ORDER BY total_spent DESC
    )                                                           AS country_rank
FROM customers
WHERE customer_id IS NOT NULL
ORDER BY country, country_rank;


-- ============================================================
-- Q5: Window function — LAG + monthly revenue delta
-- Computes month-over-month revenue change for the whole store.
-- Feeds the adoption curve line chart in the dashboard.
-- ============================================================
WITH monthly AS (
    SELECT
        DATE_FORMAT(invoice_date, '%Y-%m')         AS ym,
        ROUND(SUM(quantity * unit_price), 2)        AS monthly_revenue,
        COUNT(DISTINCT customer_id)                 AS active_customers
    FROM transactions
    WHERE quantity > 0
      AND unit_price > 0
    GROUP BY ym
)
SELECT
    ym,
    monthly_revenue,
    active_customers,
    LAG(monthly_revenue) OVER (ORDER BY ym)        AS prev_month_revenue,
    ROUND(
        (monthly_revenue - LAG(monthly_revenue) OVER (ORDER BY ym))
        / NULLIF(LAG(monthly_revenue) OVER (ORDER BY ym), 0) * 100,
        2
    )                                              AS mom_growth_pct
FROM monthly
ORDER BY ym;


-- ============================================================
-- Q6: Window function — SUM OVER (cumulative revenue)
-- Rolling cumulative revenue — product adoption curve proxy.
-- ============================================================
WITH daily AS (
    SELECT
        DATE(invoice_date)                         AS sale_date,
        ROUND(SUM(quantity * unit_price), 2)        AS daily_revenue
    FROM transactions
    WHERE quantity > 0
      AND unit_price > 0
    GROUP BY sale_date
)
SELECT
    sale_date,
    daily_revenue,
    SUM(daily_revenue) OVER (ORDER BY sale_date
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_revenue
FROM daily
ORDER BY sale_date;


-- ============================================================
-- Q7: Segment-level adoption curve
-- Monthly revenue broken out by ML-assigned segment_label.
-- Requires ml/cluster.py to have run first.
-- ============================================================
SELECT
    DATE_FORMAT(t.invoice_date, '%Y-%m')          AS ym,
    c.segment_label,
    ROUND(SUM(t.quantity * t.unit_price), 2)       AS segment_revenue,
    COUNT(DISTINCT t.customer_id)                  AS active_customers
FROM transactions t
JOIN customers c ON t.customer_id = c.customer_id
WHERE t.quantity > 0
  AND t.unit_price > 0
  AND c.segment_label IS NOT NULL
GROUP BY ym, c.segment_label
ORDER BY ym, c.segment_label;


-- ============================================================
-- Q8: Churn signal — Recency vs Monetary scatter data
-- High recency + high spend = "at risk" customers.
-- Feeds the churn scatter plot in the dashboard.
-- ============================================================
SELECT
    customer_id,
    country,
    recency_days,
    ROUND(total_spent, 2)    AS total_spent,
    num_invoices,
    segment_label
FROM customers
WHERE customer_id IS NOT NULL
ORDER BY recency_days DESC, total_spent DESC;
