"""One image, a few commands.

  seed              generate the data set, write Parquet to S3, load Aurora
  duckdb            run the report in DuckDB (source: aurora or s3)
  aurora            run the report inside Aurora (source: aurora = plain Postgres, s3 = aurora_analytics)
  verify            prove that every engine produced the same rows
"""
import argparse
import json

import psycopg

import seed as seeder
from common import BUCKET, REGION, TABLES, db, report_sql, timed, timings
from duck import attach_aurora, connect, use_s3


def run_duckdb(args) -> None:
    con = connect()
    query, name = report_sql(args.from_date, args.to_date), args.source
    with timed("setup"):
        use_s3(con)
        if args.source == "aurora":
            attach_aurora(con)
        for t in TABLES:
            origin = f"aurora.ops.{t}" if args.source == "aurora" else f"read_parquet('s3://{BUCKET}/lake/{t}/*.parquet')"
            con.execute(f"CREATE VIEW {t} AS SELECT * FROM {origin}")
    if args.pushdown:
        # Without this, DuckDB reads the tables and does the joins itself. With it, Postgres runs the whole
        # query and DuckDB only receives the finished rows.
        query, name = f"FROM postgres_query('aurora', $report${query}$report$) ORDER BY restaurant_id", "aurora-pushdown"
    target = f"s3://{BUCKET}/reports/duckdb-{name}.csv"
    with timed("report"):
        con.execute(f"COPY ({query}) TO '{target}' (FORMAT csv, HEADER)")


def run_aurora(args) -> None:
    # Same table names, different schema: ops = Aurora tables, lake = foreign tables over S3.
    schema = {"aurora": "ops", "s3": "lake"}[args.source]
    key = f"reports/aurora-{args.source}.csv"
    with psycopg.connect(**db(), autocommit=True) as con:
        con.execute(f"SET search_path = {schema}, public")
        con.execute("SET work_mem = '256MB'")  # the 4 MB default would make plain Postgres sort on disk
        if args.source == "s3" and args.cold:
            con.execute("SELECT aurora_analytics_clear_cache()")
        query = report_sql(args.from_date, args.to_date)
        with timed("report"):
            rows = con.execute(
                "SELECT rows_uploaded FROM aws_s3.query_export_to_s3(%s, "
                "aws_commons.create_s3_uri(%s, %s, %s), options := 'format csv, header true')",
                (query, BUCKET, key, REGION),
            ).fetchone()[0]
        print(json.dumps({"rows": rows}))


def run_verify(args) -> None:
    con = connect()
    use_s3(con)
    files = [f[0] for f in con.execute(f"SELECT file FROM glob('s3://{BUCKET}/reports/*.csv') ORDER BY 1").fetchall()]
    base, ok = files[0], True
    for f in files:
        rows, diff = con.execute(
            f"""WITH a AS (FROM read_csv('{base}', all_varchar=true)), b AS (FROM read_csv('{f}', all_varchar=true))
                SELECT (SELECT count(*) FROM b),
                       (SELECT count(*) FROM (FROM a EXCEPT ALL FROM b)) + (SELECT count(*) FROM (FROM b EXCEPT ALL FROM a))"""
        ).fetchone()
        ok &= diff == 0
        print(json.dumps({"file": f.rsplit("/", 1)[1], "rows": rows, "rows_different": diff}), flush=True)
    if not ok:
        raise SystemExit("reports do not match")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["seed", "duckdb", "aurora", "verify"])
    p.add_argument("--source", choices=["aurora", "s3"], default="aurora")
    p.add_argument("--from-date", default="2026-09-01")
    p.add_argument("--to-date", default="2026-12-01")
    p.add_argument("--orders", type=int, default=12_000_000, help="seed only: orders across 12 months")
    p.add_argument("--cold", action="store_true", help="aurora s3 only: clear the S3 read cache first")
    p.add_argument("--pushdown", action="store_true", help="duckdb aurora only: let Postgres run the whole query")
    args = p.parse_args()
    if args.pushdown and (args.command, args.source) != ("duckdb", "aurora"):
        p.error("--pushdown needs: duckdb --source aurora")
    {"seed": seeder.run, "duckdb": run_duckdb, "aurora": run_aurora, "verify": run_verify}[args.command](args)
    print(json.dumps({"command": args.command, "source": args.source, "timings": timings}), flush=True)


if __name__ == "__main__":
    main()
