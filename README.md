# One report, three engines

The same report, run by AWS Glue (Spark), by DuckDB in a single Fargate container, and inside Aurora PostgreSQL, which now has DuckDB built in. The repo deploys everything with CDK, runs each engine, checks that they all return the same rows, and works out what each run cost.

![Test bed](docs/images/02-test-bed.png)

**Measured results:** [bench/RESULTS.md](bench/RESULTS.md)

## The report

A food-delivery company sends every restaurant a statement: orders, sales, commission, refunds, payout, best-selling dish, and rank in its city. The query reads three months out of a 12-million-order history and writes one CSV. It lives in one file, [jobs/sql/restaurant_statement.sql](jobs/sql/restaurant_statement.sql), and all three engines run it unchanged. All data is synthetic.

| | Data in Aurora tables | Data in S3 (Parquet) |
|---|---|---|
| **Glue 6.0 Spark** | JDBC reads | `spark.read.parquet` |
| **DuckDB on Fargate** | `postgres` extension | `read_parquet` |
| **Inside Aurora** | plain Postgres SQL | `aurora_analytics` (embedded DuckDB) |

## Run it

You need Node 22, Docker, Python 3.10 or later, and AWS credentials for an account you can experiment in. They need permission to create a VPC, an Aurora cluster, a Glue job, an ECS cluster, S3 buckets and IAM roles.

**What it switches on in Aurora:** the cluster parameter `aurora_analytics.enabled`, and an IAM role attached to the cluster that can read the data in S3. Both are in [lib/duck-db-demo-stack.ts](lib/duck-db-demo-stack.ts). You need Aurora PostgreSQL 17.11 or 18.6, or newer.

```bash
npm install
export AWS_REGION=us-east-2
npx cdk bootstrap                 # once per account and region
npm run deploy                    # about 15 minutes, most of it Aurora

python3 -m venv .venv && .venv/bin/pip install -r bench/requirements.txt
.venv/bin/python bench/run.py seed            # generate the data, load S3 and Aurora
.venv/bin/python bench/run.py duckdb-s3       # run one engine
.venv/bin/python bench/run.py all --repeat 3  # run everything
.venv/bin/python bench/run.py verify          # same rows from every engine?
.venv/bin/python bench/run.py summary         # cost table

npm run destroy                   # removes everything, data included
```

> **This costs money while it is deployed**, about $2 a day before storage once Aurora has come to rest at its 0.5 ACU minimum. That takes 15 to 20 minutes with nobody connected, and it costs more until then. The benchmark runs come on top. The 28 in the results file add up to about $1.40. Run `npm run destroy` when you finish, or deploy with `-c minAcu=0` so Aurora can pause.

## How cost is measured

- **Glue:** billed seconds x workers x the DPU price, with the one-minute minimum.
- **Fargate:** image pull to task stop, x vCPU and GB prices, with the one-minute minimum.
- **Aurora:** every ACU-second above the 0.5 ACU minimum, from the start of the run until capacity is back at that minimum. Every run starts from there too. The scale-down tail is included because you pay for it. A flat line isn't enough: on the way down, capacity rests on a plateau for minutes with nobody connected.

Prices are in [bench/prices.json](bench/prices.json). Not included: storage, S3 requests, logs, data transfer, container image storage, the network endpoints, and the idle cost of having a database at all.

## Read more

- [Setting up aurora_analytics](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-analytics-getting-started.html) (AWS documentation)
- [How aurora_analytics works](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-analytics-how-it-works.html) (AWS documentation)
- [The launch announcement](https://aws.amazon.com/blogs/aws/amazon-aurora-postgresql-now-supports-direct-querying-of-apache-iceberg-and-parquet-data-in-your-data-lake/) (AWS News Blog)
- [DuckDB documentation](https://duckdb.org/docs/)

## Layout

```
lib/              CDK stack
jobs/sql/         the report, shared by every engine
jobs/container/   DuckDB job, SQL runner and data generator (one image)
jobs/glue/        the Spark version
bench/            runner, prices, results
docs/             demo SQL, diagrams and their generator
```
