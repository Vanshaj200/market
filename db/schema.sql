-- ============================================================
-- Market Research Intelligence Dashboard — MySQL Schema
-- Run: mysql -u root -p < db\schema.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS retail_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE retail_db;

-- ============================================================
-- Drop existing tables (order matters — no FK constraints but
-- keep it clean in case we add them later)
-- ============================================================
DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS customers;

-- ============================================================
-- transactions
-- Raw row-level data from online_retail.xlsx (~541k rows)
--
-- Notes:
--   invoice_no  : VARCHAR — some rows prefixed 'C' (cancellations)
--   stock_code  : VARCHAR — alphanumeric product codes (e.g. '85123A')
--   customer_id : NULLABLE — ~25% of rows have no customer (guest checkout)
--   quantity    : can be negative (returns / cancellation lines)
--   unit_price  : DECIMAL not FLOAT — money must not accumulate float error
--   tx_id       : surrogate PK — (invoice_no, stock_code) is NOT unique in
--                 raw data; same item can appear on one invoice twice
-- ============================================================
CREATE TABLE transactions (
    tx_id        BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_no   VARCHAR(20)     NOT NULL,
    stock_code   VARCHAR(20)     NOT NULL,
    description  VARCHAR(500),
    quantity     INT             NOT NULL,
    invoice_date DATETIME        NOT NULL,
    unit_price   DECIMAL(10, 2)  NOT NULL,
    customer_id  INT,
    country      VARCHAR(100)    NOT NULL,

    INDEX idx_tx_customer   (customer_id),
    INDEX idx_tx_invoice    (invoice_no),
    INDEX idx_tx_date       (invoice_date),
    INDEX idx_tx_country    (country),
    INDEX idx_tx_stockcode  (stock_code)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

-- ============================================================
-- customers
-- One row per unique customer_id.
-- Populated in two passes:
--   1. etl/load_data.py  — fills country, total_spent, num_invoices, recency_days
--   2. ml/cluster.py     — fills segment_id, segment_label
-- segment_id / segment_label are nullable until the ML pipeline runs.
-- No FK to transactions on customer_id because ~135k tx rows have NULL
-- customer_id (guest orders) — enforcing FK would break the load.
-- ============================================================
CREATE TABLE customers (
    customer_id    INT            PRIMARY KEY,
    country        VARCHAR(100)   NOT NULL,
    total_spent    DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    num_invoices   INT            NOT NULL DEFAULT 0,
    recency_days   INT,
    segment_id     INT,
    segment_label  VARCHAR(50),

    INDEX idx_cust_country  (country),
    INDEX idx_cust_segment  (segment_id)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;
