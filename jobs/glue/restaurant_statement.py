"""Restaurant statement as a Glue Spark job. Same SQL file as the other engines."""
import json
import sys
from urllib.parse import urlparse

import boto3
from awsglue.utils import getResolvedOptions
from pyspark.sql import SparkSession

args = getResolvedOptions(sys.argv, ["bucket", "sql_uri", "db_host", "db_name", "db_secret_arn", "source"])
FROM_DATE, TO_DATE = "2026-09-01", "2026-12-01"
spark = SparkSession.builder.appName("restaurant-statement").getOrCreate()
s3 = boto3.client("s3")


def jdbc(query: str, split_on: str | None = None):
    """Filter in the database, and read big tables over several connections."""
    secret = json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=args["db_secret_arn"])["SecretString"])
    reader = (
        spark.read.format("jdbc")
        .option("url", f"jdbc:postgresql://{args['db_host']}:5432/{args['db_name']}?sslmode=require")
        .option("driver", "org.postgresql.Driver")
        .option("user", secret["username"])
        .option("password", secret["password"])
        .option("fetchsize", 10000)
        .option("dbtable", f"({query}) q")
    )
    if split_on:
        reader = (
            reader.option("partitionColumn", split_on)
            .option("lowerBound", FROM_DATE)
            .option("upperBound", TO_DATE)
            .option("numPartitions", 8)
        )
    return reader.load()


if args["source"] == "aurora":
    period = f"order_date >= DATE '{FROM_DATE}' AND order_date < DATE '{TO_DATE}'"
    tables = {
        "restaurants": jdbc("SELECT restaurant_id, name, city FROM ops.restaurants"),
        "orders": jdbc(
            "SELECT order_id, restaurant_id, order_date, status, subtotal_cents, commission_cents "
            f"FROM ops.orders WHERE {period}", "order_date"),
        "order_items": jdbc(
            f"SELECT order_id, order_date, dish_id, dish_name, quantity FROM ops.order_items WHERE {period}", "order_date"),
        "refunds": jdbc("SELECT order_id, amount_cents FROM ops.refunds"),
    }
else:
    names = ("restaurants", "orders", "order_items", "refunds")
    tables = {t: spark.read.parquet(f"s3://{args['bucket']}/lake/{t}/") for t in names}

for name, df in tables.items():
    df.createOrReplaceTempView(name)

sql_at = urlparse(args["sql_uri"])
sql = s3.get_object(Bucket=sql_at.netloc, Key=sql_at.path.lstrip("/"))["Body"].read().decode()
report = spark.sql(sql.replace("{from_date}", FROM_DATE).replace("{to_date}", TO_DATE))

# Spark writes a folder of part files. One consumer wants one file, so: coalesce, then copy to the real name.
staging = f"tmp/glue-{args['source']}"
report.coalesce(1).write.mode("overwrite").option("header", True).csv(f"s3://{args['bucket']}/{staging}")
part = next(o["Key"] for o in s3.list_objects_v2(Bucket=args["bucket"], Prefix=staging)["Contents"] if o["Key"].endswith(".csv"))
s3.copy_object(Bucket=args["bucket"], CopySource={"Bucket": args["bucket"], "Key": part}, Key=f"reports/glue-{args['source']}.csv")
