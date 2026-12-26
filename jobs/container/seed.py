"""Generate a food-delivery data set with DuckDB, then put the same rows in S3 and in Aurora.

Every value comes from a hash of the key, not random(), so two runs create identical data.
"""
import psycopg

from common import BUCKET, REGION, TABLES, db, timed
from duck import attach_aurora, connect, use_s3

RESTAURANTS = 20_000
FIRST_MONTH = "2025-12-01"

RESTAURANT_SQL = f"""
SELECT i::INTEGER AS restaurant_id,
       (['Golden','Little','Blue','Corner','Royal','Urban','Smoky','Green'])[1 + h(i, 'a', 8)] || ' ' ||
       (['Wok','Oven','Spoon','Grill','Bowl','Kitchen','Table','Garden'])[1 + h(i, 'b', 8)] || ' ' || i AS name,
       (['Lisbon','Austin','Osaka','Lagos','Leeds','Quito','Oslo','Perth','Cork','Turin'])[1 + h(i, 'c', 10)] AS city,
       15 + h(i, 'd', 16) AS commission_pct
FROM range(1, {RESTAURANTS} + 1) t(i)
"""

# u*u skews orders towards a few busy restaurants, like real life.
ORDERS_SQL = """
SELECT order_id, restaurant_id, customer_id, order_date, status, subtotal_cents,
       (subtotal_cents * commission_pct // 100)::INTEGER AS commission_cents
FROM (
    SELECT id::BIGINT AS order_id,
           (1 + floor({restaurants} * pow(h(id, 'r', 1000000) / 1000000.0, 2)))::INTEGER AS restaurant_id,
           1 + h(id, 'c', 800000) AS customer_id,
           (DATE '{month}' + h(id, 'd', {days}))::DATE AS order_date,
           CASE WHEN h(id, 's', 100) < 94 THEN 'delivered' ELSE 'cancelled' END AS status,
           900 + h(id, 'm', 6000) AS subtotal_cents
    FROM range({first}, {last}) t(id)
) JOIN restaurants USING (restaurant_id)
"""

ITEMS_SQL = """
SELECT order_id * 10 + n AS order_item_id, order_id, order_date, dish_id,
       (['Spicy','Classic','House','Crispy','Grilled'])[1 + dish_id % 5] || ' ' ||
       (['Noodles','Burger','Curry','Salad','Dumplings','Tacos','Pizza'])[1 + dish_id % 7] AS dish_name,
       1 + h(order_id * 10 + n, 'q', 3) AS quantity,
       400 + h(dish_id, 'p', 2200) AS unit_price_cents
FROM (SELECT order_id, order_date, n, restaurant_id * 100 + h(order_id * 10 + n, 'x', 25) AS dish_id
      FROM (SELECT order_id, order_date, restaurant_id, unnest(range(1 + h(order_id, 'n', 5))) AS n FROM month_orders))
"""

REFUNDS_SQL = """
SELECT order_id AS refund_id, order_id, 100 + h(order_id, 'f', 800) AS amount_cents,
       (['late','missing item','wrong order','quality'])[1 + h(order_id, 'w', 4)] AS reason
FROM month_orders WHERE status = 'delivered' AND h(order_id, 'z', 100) < 3
"""

DDL = """
DROP SCHEMA IF EXISTS ops CASCADE;
CREATE SCHEMA ops;
CREATE TABLE ops.restaurants (restaurant_id int, name text, city text, commission_pct int);
CREATE TABLE ops.orders (order_id bigint, restaurant_id int, customer_id int, order_date date, status text,
                         subtotal_cents int, commission_cents int);
CREATE TABLE ops.order_items (order_item_id bigint, order_id bigint, order_date date, dish_id int, dish_name text,
                              quantity int, unit_price_cents int);
CREATE TABLE ops.refunds (refund_id bigint, order_id bigint, amount_cents int, reason text);
"""

INDEXES = [
    "ALTER TABLE ops.restaurants ADD PRIMARY KEY (restaurant_id)",
    "ALTER TABLE ops.orders ADD PRIMARY KEY (order_id)",
    "ALTER TABLE ops.order_items ADD PRIMARY KEY (order_item_id)",
    "ALTER TABLE ops.refunds ADD PRIMARY KEY (refund_id)",
    "CREATE INDEX ON ops.orders (order_date)",
    "CREATE INDEX ON ops.order_items (order_date)",
    "VACUUM (ANALYZE) ops.restaurants",
    "VACUUM (ANALYZE) ops.orders",
    "VACUUM (ANALYZE) ops.order_items",
    "VACUUM (ANALYZE) ops.refunds",
]

# Foreign tables hold no data. Empty parentheses = read the columns from the Parquet files.
# restaurants stays a normal Aurora table: this is the "live row joined with S3 history" case.
LAKE = """
CREATE EXTENSION IF NOT EXISTS aurora_analytics;
CREATE EXTENSION IF NOT EXISTS aws_s3 CASCADE;
DROP SCHEMA IF EXISTS lake CASCADE;
CREATE SCHEMA lake;
CREATE VIEW lake.restaurants AS
    SELECT restaurant_id, name COLLATE "C" AS name, city COLLATE "C" AS city, commission_pct FROM ops.restaurants;
"""


def generate(con, orders: int, sink) -> None:
    con.execute("CREATE MACRO h(key, salt, n) AS (hash(key, salt) % n)::INTEGER")  # repeatable "random" 0..n-1
    con.execute(f"CREATE TABLE restaurants AS {RESTAURANT_SQL}")
    sink("restaurants", "all", "restaurants")
    per_month = orders // 12
    for m in range(12):
        month, days = con.execute(
            f"SELECT d::VARCHAR, day(last_day(d)) FROM (SELECT (DATE '{FIRST_MONTH}' + INTERVAL {m} MONTH)::DATE d)"
        ).fetchone()
        first = 1 + m * per_month
        con.execute("CREATE OR REPLACE TABLE month_orders AS " + ORDERS_SQL.format(
            restaurants=RESTAURANTS, month=month, days=days, first=first, last=first + per_month))
        sink("orders", month[:7], "month_orders")
        con.execute(f"CREATE OR REPLACE TABLE month_items AS {ITEMS_SQL}")
        sink("order_items", month[:7], "month_items")
        con.execute(f"CREATE OR REPLACE TABLE month_refunds AS {REFUNDS_SQL}")
        sink("refunds", month[:7], "month_refunds")


def run(args) -> None:
    con = connect()
    use_s3(con)
    settings = db()
    with psycopg.connect(**settings, autocommit=True) as pg:
        pg.execute(DDL)
    attach_aurora(con, read_only=False)

    def sink(table: str, part: str, source: str) -> None:
        con.execute(f"COPY (FROM {source}) TO 's3://{BUCKET}/lake/{table}/{part}.parquet' (FORMAT parquet, COMPRESSION zstd)")
        con.execute(f"INSERT INTO aurora.ops.{table} FROM {source}")

    with timed("generate_and_load"):
        generate(con, args.orders, sink)

    with psycopg.connect(**settings, autocommit=True) as pg:
        with timed("indexes_and_stats"):
            for stmt in INDEXES:
                pg.execute(stmt)
        with timed("foreign_tables"):
            pg.execute(LAKE)
            for t in TABLES[1:]:
                pg.execute(
                    f"CREATE FOREIGN TABLE lake.{t} () SERVER aurora_analytics_server "
                    f"OPTIONS (location 's3://{BUCKET}/lake/{t}/', format 'parquet', region '{REGION}')")
        for t in TABLES:
            n, size = pg.execute(f"SELECT count(*), pg_size_pretty(pg_total_relation_size('ops.{t}')) FROM ops.{t}").fetchone()
            print(f'{{"table": "{t}", "rows": {n}, "aurora_size": "{size}"}}', flush=True)
