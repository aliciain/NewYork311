-- NYC 311 analysis queries (SQLite 3.25+; needs window function support)
-- Table: requests  (loaded from data/clean/311_clean_2025.csv by run_sql.py)
-- Each block starts with "-- name: <name>" so run_sql.py can run them one by one.
-- SQLite has no MEDIAN function, so medians use ROW_NUMBER and COUNT windows.
-- (In DuckDB or Postgres you could replace those with MEDIAN(...) or
--  PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ...).)

-- name: setup_views
-- v_all  = every request that was closed properly (valid resolution time)
-- v_trim = same, minus rows flagged as extreme in clean_311.py
DROP VIEW IF EXISTS v_all;
DROP VIEW IF EXISTS v_trim;
CREATE VIEW v_all AS
SELECT * FROM requests
WHERE resolution_hours IS NOT NULL;
CREATE VIEW v_trim AS
SELECT * FROM v_all
WHERE extreme_resolution = 0;

-- name: q1_overview
-- Sanity check: how many rows, how many open, how many extreme
SELECT COUNT(*)                              AS total_requests,
       SUM(is_open)                          AS still_open,
       SUM(closed_before_created)            AS date_errors,
       SUM(extreme_resolution)               AS extreme_flagged,
       ROUND(AVG(is_open) * 100, 2)          AS pct_open
FROM requests;

-- name: q2_median_by_problem_type
-- Median resolution time by problem type (at least 100 requests),
-- with and without the extreme rows, to show the cutoff's effect.
WITH ranked_all AS (
    SELECT complaint_type, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY complaint_type ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY complaint_type) AS n
    FROM v_all
),
med_all AS (
    SELECT complaint_type, MAX(n) AS n, AVG(resolution_hours) AS median_all
    FROM ranked_all
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY complaint_type
),
ranked_trim AS (
    SELECT complaint_type, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY complaint_type ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY complaint_type) AS n
    FROM v_trim
),
med_trim AS (
    SELECT complaint_type, AVG(resolution_hours) AS median_trimmed
    FROM ranked_trim
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY complaint_type
)
SELECT a.complaint_type, a.n AS requests,
       ROUND(a.median_all, 1)        AS median_hours_all,
       ROUND(t.median_trimmed, 1)    AS median_hours_trimmed
FROM med_all a
JOIN med_trim t USING (complaint_type)
WHERE a.n >= 100
ORDER BY a.median_all DESC
LIMIT 25;

-- name: q3_median_by_borough
WITH ranked AS (
    SELECT borough, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY borough ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY borough) AS n
    FROM v_trim
    WHERE borough IS NOT NULL
)
SELECT borough, MAX(n) AS requests,
       ROUND(AVG(resolution_hours), 1) AS median_hours
FROM ranked
WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
GROUP BY borough
ORDER BY median_hours DESC;

-- name: q4_median_by_agency
WITH ranked AS (
    SELECT agency, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY agency ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY agency) AS n
    FROM v_trim
)
SELECT agency, MAX(n) AS requests,
       ROUND(AVG(resolution_hours), 1) AS median_hours
FROM ranked
WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
GROUP BY agency
HAVING MAX(n) >= 100
ORDER BY median_hours DESC;

-- name: q5_slowest_problem_types_within_each_borough
-- Window function: rank problem types inside each borough by median time
WITH ranked AS (
    SELECT borough, complaint_type, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY borough, complaint_type
                              ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY borough, complaint_type) AS n
    FROM v_trim
    WHERE borough IS NOT NULL
),
medians AS (
    SELECT borough, complaint_type, MAX(n) AS requests,
           AVG(resolution_hours) AS median_hours
    FROM ranked
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY borough, complaint_type
    HAVING MAX(n) >= 100
),
ranked_medians AS (
    SELECT *,
           RANK() OVER (PARTITION BY borough ORDER BY median_hours DESC) AS slowness_rank
    FROM medians
)
SELECT borough, slowness_rank, complaint_type, requests,
       ROUND(median_hours, 1) AS median_hours
FROM ranked_medians
WHERE slowness_rank <= 3
ORDER BY borough, slowness_rank;

-- name: q6_monthly_trend
-- CTE + LAG: monthly volume, median resolution time, and month-over-month change
WITH monthly_ranked AS (
    SELECT strftime('%Y-%m', created_date) AS month, resolution_hours,
           ROW_NUMBER() OVER (PARTITION BY strftime('%Y-%m', created_date)
                              ORDER BY resolution_hours) AS rn,
           COUNT(*)     OVER (PARTITION BY strftime('%Y-%m', created_date)) AS n
    FROM v_trim
),
monthly AS (
    SELECT month, MAX(n) AS requests,
           AVG(resolution_hours) AS median_hours
    FROM monthly_ranked
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY month
)
SELECT month, requests,
       ROUND(median_hours, 1) AS median_hours,
       ROUND(median_hours - LAG(median_hours) OVER (ORDER BY month), 1) AS change_vs_prior_month
FROM monthly
ORDER BY month;

-- name: q7_open_rate_by_borough
-- Share of requests still open, a different angle than resolution time
SELECT borough,
       COUNT(*)                         AS requests,
       SUM(is_open)                     AS still_open,
       ROUND(AVG(is_open) * 100, 2)     AS pct_open
FROM requests
WHERE borough IS NOT NULL
GROUP BY borough
ORDER BY pct_open DESC;