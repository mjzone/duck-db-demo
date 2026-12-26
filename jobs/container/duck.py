"""DuckDB helpers: open a connection, point it at S3, attach Aurora."""
import os

import duckdb

from common import REGION, db


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{os.environ.get('MEMORY_LIMIT', '4GB')}'")
    con.execute("SET temp_directory = '/tmp/duckdb'")  # joins that outgrow memory spill here
    con.execute("SET preserve_insertion_order = false")
    return con


def use_s3(con) -> None:
    con.execute("LOAD httpfs; LOAD aws;")
    con.execute(f"CREATE SECRET lake (TYPE s3, PROVIDER credential_chain, REGION '{REGION}')")


def attach_aurora(con, read_only: bool = True) -> None:
    s = db()
    con.execute("LOAD postgres;")
    con.execute(
        "CREATE SECRET aurora (TYPE postgres, HOST '{host}', PORT {port}, DATABASE '{dbname}', "
        "USER '{user}', PASSWORD '{pw}')".format(**s, pw=s["password"].replace("'", "''"))
    )
    options = "TYPE postgres, SECRET aurora" + (", READ_ONLY" if read_only else "")
    # The Postgres settings only matter when a whole query is sent over. They match what run_aurora uses.
    settings = "options=''-c search_path=ops,public -c work_mem=256MB''"
    con.execute(f"ATTACH 'sslmode={s['sslmode']} {settings}' AS aurora ({options})")
