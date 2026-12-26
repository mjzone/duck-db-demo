# Results

One report over 12 million made-up orders, run on eleven setups. Every run wrote the same 20,000 rows. Region: US East (Ohio), December 2026. Prices are in [prices.json](prices.json), and every single run is in [results.jsonl](results.jsonl).

## The setup

| | |
|---|---|
| **AWS Glue** | Version 6.0, G.1X workers (1 DPU, 4 vCPU and 16 GB each), with 10 workers and with 2. One worker runs the Spark driver, the others run one executor each. |
| **DuckDB on Fargate** | DuckDB 2.0.1 on ARM64, 4 vCPU and 16 GB. The small setup has 1 vCPU and 4 GB. |
| **Aurora** | PostgreSQL 17.11, one Serverless v2 instance, 0.5 to 16 ACU |
| **Data** | One year: 12,000,000 orders, 35,996,523 order items, 335,985 refunds, 20,000 restaurants. The report reads the last three months. |
| **Size** | 4.8 GB in Aurora, indexes included. 396 MB in S3, as 37 Parquet files (zstd). |
| **Repeats** | Three runs with S3 data, two runs with Aurora tables |
| **Start of a run** | Aurora is idle at 0.5 ACU. For `aurora_analytics`, cold and warm cache are separate setups. |
| **Prices** | US East (Ohio), AWS Price List API, 26 December 2026 |

## Cost and time

Each number is the median (the middle value) of the runs in the "Runs" column. With two runs, that is their average. "Total per run" times 1,000 gives the figures in the article.

<!-- table:start -->
| Run | Size | Runs | Work (s) | Billed (s) | Job cost | Peak ACU | Aurora cost | Total per run |
|---|---|---|---|---|---|---|---|---|
| glue-aurora-10w | 10 x G.1X | 2 | 81.0 | 81 | $0.0693 | 4.9 | $0.0727 | $0.1420 |
| glue-aurora-2w | 2 x G.1X | 2 | 87.0 | 87 | $0.0149 | 5.7 | $0.0862 | $0.1011 |
| duckdb-aurora | 4 vCPU / 16 GB | 2 | 10.7 | 60 | $0.0031 | 3.9 | $0.0690 | $0.0721 |
| duckdb-aurora-pushdown | 4 vCPU / 16 GB | 2 | 26.7 | 60 | $0.0031 | 4.0 | $0.0886 | $0.0917 |
| aurora-sql | 0.25 vCPU / 0.5 GB | 2 | 27.5 | 60 | $0.0002 | 4.5 | $0.0865 | $0.0867 |
| aurora-analytics-cold | 0.25 vCPU / 0.5 GB | 3 | 14.4 | 60 | $0.0002 | 2.1 | $0.0272 | $0.0274 |
| aurora-analytics-warm | 0.25 vCPU / 0.5 GB | 3 | 4.5 | 60 | $0.0002 | 1.5 | $0.0102 | $0.0104 |
| glue-s3-10w | 10 x G.1X | 3 | 78.0 | 78 | $0.0667 | 0.0 | $0.0000 | $0.0667 |
| glue-s3-2w | 2 x G.1X | 3 | 72.0 | 72 | $0.0123 | 0.0 | $0.0000 | $0.0123 |
| duckdb-s3 | 4 vCPU / 16 GB | 3 | 1.2 | 60 | $0.0031 | 0.0 | $0.0000 | $0.0031 |
| duckdb-s3-small | 1 vCPU / 4 GB | 3 | 3.7 | 60 | $0.0008 | 0.0 | $0.0000 | $0.0008 |
<!-- table:end -->

- **Names:** `10w` and `2w` are the number of Glue workers. `cold` empties Aurora's S3 cache before the run. `warm` finds the files still in the cache.
- **Pushdown** means DuckDB passes the whole query on, and Postgres runs it. In `duckdb-aurora`, DuckDB reads the tables and does the joins itself.
- **Work** is the time spent on the report. For Glue it is the whole job run, because that is what Glue bills.
- **Billed** is never less than 60 seconds, for Glue and for Fargate.

## The runs that touched Aurora, one by one

These vary more than the others, so the median alone doesn't tell the whole story.

<!-- runs:start -->
| Run | Work (s) | Peak ACU | Minutes until idle again | Job cost | Aurora cost | Total |
|---|---|---|---|---|---|---|
| glue-aurora-10w | 86.0 | 4.3 | 17.0 | $0.0736 | $0.0694 | $0.1430 |
| glue-aurora-10w | 76.0 | 5.4 | 17.1 | $0.0650 | $0.0760 | $0.1410 |
| glue-aurora-2w | 94.0 | 5.0 | 16.9 | $0.0161 | $0.0808 | $0.0969 |
| glue-aurora-2w | 80.0 | 6.4 | 17.0 | $0.0137 | $0.0916 | $0.1053 |
| duckdb-aurora | 10.1 | 3.5 | 17.8 | $0.0031 | $0.0689 | $0.0720 |
| duckdb-aurora | 11.3 | 4.2 | 17.0 | $0.0031 | $0.0692 | $0.0723 |
| duckdb-aurora-pushdown | 26.6 | 4.0 | 15.6 | $0.0031 | $0.0885 | $0.0916 |
| duckdb-aurora-pushdown | 26.8 | 4.0 | 15.6 | $0.0031 | $0.0887 | $0.0918 |
| aurora-sql | 27.7 | 4.5 | 16.8 | $0.0002 | $0.0742 | $0.0743 |
| aurora-sql | 27.3 | 4.5 | 15.7 | $0.0002 | $0.0988 | $0.0990 |
| aurora-analytics-cold | 14.0 | 2.5 | 10.6 | $0.0002 | $0.0340 | $0.0341 |
| aurora-analytics-cold | 14.4 | 2.1 | 10.8 | $0.0002 | $0.0272 | $0.0274 |
| aurora-analytics-cold | 14.7 | 2.0 | 10.9 | $0.0002 | $0.0267 | $0.0268 |
| aurora-analytics-warm | 4.4 | 0.6 | 0.4 | $0.0002 | $0.0002 | $0.0004 |
| aurora-analytics-warm | 4.8 | 1.5 | 5.0 | $0.0002 | $0.0103 | $0.0104 |
| aurora-analytics-warm | 4.5 | 1.5 | 5.0 | $0.0002 | $0.0102 | $0.0104 |
<!-- runs:end -->

## Three ways to ask the same Aurora

These runs measure speed only. Aurora was already awake, and the runs went one after another in a changing order. Every run is in [awake.jsonl](awake.jsonl).

| Way | Round 1 (s) | Round 2 (s) | Round 3 (s) | Median (s) |
|---|---|---|---|---|
| Plain SQL (`aurora-sql`) | 16.9 | 11.8 | 11.9 | 11.9 |
| DuckDB passes the query on (`duckdb-aurora-pushdown`) | 11.6 | 11.6 | 11.7 | 11.6 |
| DuckDB reads the tables (`duckdb-aurora`) | 8.9 | 2.5 | 2.5 | 2.5 |

The first two take the same time because Postgres does the same work in both. The third moves about 12 million rows over the network instead of 20,000, and is still faster. DuckDB can use the container's four vCPUs, while Postgres ran this query on one: `EXPLAIN ANALYZE` showed no parallel workers, and switching them off changed nothing.

## How the cost is measured

The job part is Glue DPU-hours, or Fargate vCPU-hours and GB-hours.

The Aurora part is the extra capacity the run caused. The script waits until Aurora sits at its configured minimum (0.5 ACU) with nobody connected, starts the run, and adds up all capacity above the minimum until Aurora is back there. The time after the query counts too, because you pay for it.

The minimum itself isn't in these numbers. You pay for that whether a job runs or not.

Also not included: storage, S3 requests, logs, data transfer, container image storage and the network endpoints.

## Runs I threw away

Six earlier Aurora runs are not in the table, because my script stopped counting too soon. Aurora rests at 2.5, 2 and 1.5 ACU for minutes on its way down.

1. The first version stopped as soon as capacity stopped changing.
2. The second version waited longer, but still took one of those rests for idle.

Both versions made Aurora look cheaper than it is. The script now waits for the configured minimum, and I ran those setups again.

## What this doesn't tell you

- **A busy database.** Aurora was idle before every run. A database that already has spare capacity may add far less.
- **Provisioned Aurora.** I only tested Serverless v2.
- **Bigger data.** At this size, start-up time and one-minute minimums decide most of the bill.
- **Many jobs at once, or a different file layout.** One report shape, one layout, and few repeats. Read these as orders of magnitude, not as a ranking.

## rank() and row_number() are not the same

The report numbers the restaurants in each city with `row_number()`, because `aurora_analytics` could not take `rank()` over in Aurora PostgreSQL 17.11. The two differ when restaurants tie on sales: `rank()` gives both the same place, `row_number()` puts one ahead, here by restaurant ID. In this data set that changes the place of 34 of the 20,000 restaurants.

## Repeat it

```bash
python bench/run.py all --repeat 3
python bench/run.py verify
python bench/run.py summary
python bench/awake.py            # speed only, about 12 minutes
```

Aurora runs go one at a time and wait for idle in between, so three rounds take about six hours.
