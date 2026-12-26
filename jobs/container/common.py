"""Settings and small helpers shared by every command in this image."""
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

import boto3

BUCKET = os.environ.get("BUCKET", "")
REGION = os.environ.get("AWS_REGION", "us-east-2")
TABLES = ("restaurants", "orders", "order_items", "refunds")
timings: dict[str, float] = {}


@contextmanager
def timed(step: str):
    start = time.perf_counter()
    yield
    timings[step] = round(time.perf_counter() - start, 2)
    print(json.dumps({"step": step, "seconds": timings[step]}), flush=True)


def db() -> dict:
    """Connection settings: a secret in AWS, plain variables on a laptop."""
    arn = os.environ.get("DB_SECRET_ARN")
    if arn:
        secret = json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"])
        user, password, sslmode = secret["username"], secret["password"], "require"
    else:
        user, password, sslmode = os.environ["DB_USER"], os.environ["DB_PASSWORD"], "prefer"
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ["DB_NAME"],
        "user": user,
        "password": password,
        "sslmode": sslmode,
    }


def report_sql(from_date: str, to_date: str) -> str:
    text = (Path(__file__).parent / "sql" / "restaurant_statement.sql").read_text()
    return text.replace("{from_date}", from_date).replace("{to_date}", to_date)
