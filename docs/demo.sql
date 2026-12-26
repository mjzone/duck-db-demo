-- Paste these into the RDS query editor one block at a time (cluster login: the stack's secret).

-- 1. Same rows, two homes. ops = Aurora tables, lake = foreign tables over Parquet in S3.
SELECT count(*) FROM ops.orders;
SELECT count(*) FROM lake.orders;

-- 2. No foreign table: Postgres runs it. Look for "Parallel Seq Scan" and "HashAggregate".
EXPLAIN (COSTS OFF)
SELECT status, count(*), sum(subtotal_cents) FROM ops.orders GROUP BY status;

-- 3. Foreign table: DuckDB runs it. Look for one "Custom Scan" with READ_PARQUET inside.
EXPLAIN (COSTS OFF)
SELECT status, count(*), sum(subtotal_cents) FROM lake.orders GROUP BY status;

-- 4. Live Aurora rows joined with S3 history. "POSTGRES_SCAN" is DuckDB reading the Aurora table.
EXPLAIN (COSTS OFF)
SELECT r.city, sum(o.subtotal_cents) AS gross_cents
FROM lake.orders o JOIN lake.restaurants r ON r.restaurant_id = o.restaurant_id
GROUP BY r.city;

-- 5. The gotcha: the same join on the raw table. Its text column uses the database collation,
--    which DuckDB does not support, so only the scan is pushed down and Postgres does the rest.
EXPLAIN (VERBOSE, COSTS OFF)
SELECT r.city, sum(o.subtotal_cents) AS gross_cents
FROM lake.orders o JOIN ops.restaurants r ON r.restaurant_id = o.restaurant_id
GROUP BY r.city;

-- 6. The other gotcha: one unsupported function. Run it, then change rank() to row_number() and run it again.
--    The plan flips from "WindowAgg" (Postgres) to one "Custom Scan" (DuckDB).
EXPLAIN (VERBOSE, COSTS OFF)
SELECT restaurant_id, gross_cents, rank() OVER (ORDER BY gross_cents DESC) AS position
FROM (SELECT restaurant_id, sum(subtotal_cents) AS gross_cents FROM lake.orders GROUP BY restaurant_id) s;

-- 7. Did the data come from S3 or from the local cache? Run the report first (bench/run.py aurora-analytics-warm).
SELECT calls,
       pg_size_pretty(analytics_remote_read_bytes) AS from_s3,
       pg_size_pretty(analytics_cache_hit_bytes)   AS from_cache,
       left(query, 80)                             AS query
FROM aurora_analytics_stat_statements()
ORDER BY analytics_remote_read_bytes + analytics_cache_hit_bytes DESC LIMIT 5;

-- 8. Which window functions can DuckDB take over? Anything marked false drags its query back to Postgres.
SELECT p.proname AS window_function, f.oid IS NOT NULL AS pushed_to_duckdb
FROM pg_proc p
LEFT JOIN aurora_analytics_available_features() f ON f.oid = p.oid AND f.feature_type = 'function'
WHERE p.prokind = 'w'
GROUP BY 1, 2 ORDER BY 2 DESC, 1;
