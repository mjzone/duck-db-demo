"""Run one engine and work out what that run cost.

  python bench/run.py seed
  python bench/run.py duckdb-aurora --repeat 3
  python bench/run.py all --repeat 3
  python bench/run.py on-aurora --repeat 3
  python bench/run.py verify
  python bench/run.py summary

Cost has two parts, and both are measured:
  job     Glue DPU-hours, or Fargate vCPU-hours + GB-hours (image pull to stop, 1-minute minimum)
  aurora  ACU-hours above the configured minimum, from the start of the run until capacity is back at that minimum
"""
import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3

HERE = Path(__file__).parent
OUT = json.loads((HERE.parent / "outputs.json").read_text())["DuckDbDemo"]
PRICE = json.loads((HERE / "prices.json").read_text())
RESULTS = HERE / "results.jsonl"
REGION = OUT["ClusterArn"].split(":")[3]
ecs, glue, cw, logs, rds = (boto3.client(s, region_name=REGION) for s in ("ecs", "glue", "cloudwatch", "logs", "rds"))

# name -> (kind, settings, does it touch Aurora?)
RUNS = {
    "glue-aurora-10w": ("glue", {"source": "aurora", "workers": 10}, True),
    "glue-aurora-2w": ("glue", {"source": "aurora", "workers": 2}, True),
    "duckdb-aurora": ("ecs", {"task": "DuckdbTaskDef", "cmd": ["duckdb", "--source", "aurora"]}, True),
    "duckdb-aurora-pushdown": ("ecs", {"task": "DuckdbTaskDef", "cmd": ["duckdb", "--source", "aurora", "--pushdown"]}, True),
    "aurora-sql": ("ecs", {"task": "SqlTaskDef", "cmd": ["aurora", "--source", "aurora"]}, True),
    "aurora-analytics-cold": ("ecs", {"task": "SqlTaskDef", "cmd": ["aurora", "--source", "s3", "--cold"]}, True),
    "aurora-analytics-warm": ("ecs", {"task": "SqlTaskDef", "cmd": ["aurora", "--source", "s3"]}, True),
    "glue-s3-10w": ("glue", {"source": "s3", "workers": 10}, False),
    "glue-s3-2w": ("glue", {"source": "s3", "workers": 2}, False),
    "duckdb-s3": ("ecs", {"task": "DuckdbTaskDef", "cmd": ["duckdb", "--source", "s3"]}, False),
    "duckdb-s3-small": ("ecs", {"task": "DuckdbTaskDef", "cmd": ["duckdb", "--source", "s3"], "vcpu": 1, "gb": 4}, False),
}


def run_task(task: str, cmd: list[str], vcpu: int | None = None, gb: int | None = None) -> dict:
    container = {"name": "job", "command": cmd}
    overrides: dict = {"containerOverrides": [container]}
    if vcpu and gb:  # same task definition, smaller machine
        overrides |= {"cpu": str(vcpu * 1024), "memory": str(gb * 1024)}
        container["environment"] = [{"name": "MEMORY_LIMIT", "value": f"{gb * 0.75:g}GB"}]
    arn = ecs.run_task(
        cluster=OUT["EcsCluster"], taskDefinition=OUT[task], launchType="FARGATE",
        networkConfiguration={"awsvpcConfiguration": {
            "subnets": OUT["TaskSubnets"].split(","), "securityGroups": [OUT["TaskSecurityGroup"]], "assignPublicIp": "ENABLED"}},
        overrides=overrides,
    )["tasks"][0]["taskArn"]
    while True:
        t = ecs.describe_tasks(cluster=OUT["EcsCluster"], tasks=[arn])["tasks"][0]
        if t["lastStatus"] == "STOPPED":
            break
        time.sleep(3)
    lines = task_log(arn.rsplit("/", 1)[1])
    code = t["containers"][0].get("exitCode")
    if code != 0:
        raise RuntimeError(f"{task} exit={code} {t.get('stoppedReason')}\n" + "\n".join(lines[-15:]))
    billed = max(60, (t["stoppedAt"] - t["pullStartedAt"]).total_seconds())
    vcpu, gb = int(t["cpu"]) / 1024, int(t["memory"]) / 1024
    cost = billed / 3600 * (vcpu * PRICE["fargate_arm_vcpu_hour"] + gb * PRICE["fargate_arm_gb_hour"])
    last = json.loads(lines[-1]) if lines and lines[-1].startswith("{") else {}
    return {"start": t["createdAt"], "end": t["stoppedAt"], "work_s": last.get("timings", {}).get("report"),
            "billed_s": round(billed), "size": f"{vcpu:g} vCPU / {gb:g} GB", "job_usd": cost, "log": lines}


def task_log(task_id: str) -> list[str]:
    for _ in range(10):
        found = [s["logStreamName"] for p in logs.get_paginator("describe_log_streams").paginate(logGroupName=OUT["TaskLogGroup"])
                 for s in p["logStreams"] if s["logStreamName"].endswith(task_id)]
        if found:
            events = logs.get_log_events(logGroupName=OUT["TaskLogGroup"], logStreamName=found[0], startFromHead=True)["events"]
            if events:
                return [e["message"] for e in events]
        time.sleep(2)
    return []


def run_glue(source: str, workers: int) -> dict:
    name = OUT["GlueJobName"]
    run_id = glue.start_job_run(JobName=name, WorkerType="G.1X", NumberOfWorkers=workers, Arguments={"--source": source})["JobRunId"]
    while True:
        r = glue.get_job_run(JobName=name, RunId=run_id)["JobRun"]
        if r["JobRunState"] in ("SUCCEEDED", "FAILED", "ERROR", "TIMEOUT", "STOPPED"):
            break
        time.sleep(5)
    if r["JobRunState"] != "SUCCEEDED":
        raise RuntimeError(f"glue {r['JobRunState']}: {r.get('ErrorMessage')}")
    billed = max(60, r["ExecutionTime"])
    return {"start": r["StartedOn"], "end": r["CompletedOn"], "work_s": r["ExecutionTime"], "billed_s": billed,
            "size": f"{workers} x G.1X", "job_usd": billed / 3600 * workers * PRICE["glue6_dpu_hour"]}


def metric(name: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    data = cw.get_metric_statistics(
        Namespace="AWS/RDS", MetricName=name, Statistics=["Average"], Period=60,
        Dimensions=[{"Name": "DBClusterIdentifier", "Value": OUT["ClusterId"]}], StartTime=start, EndTime=end)
    return sorted((p["Timestamp"], p["Average"]) for p in data["Datapoints"])


def idle_level() -> float:
    """The configured minimum. Aurora does get back there, but it can take 20 minutes, with long rests on the way.
    Starting a run from one of those rests makes the run look cheaper than it is."""
    cluster = rds.describe_db_clusters(DBClusterIdentifier=OUT["ClusterId"])["DBClusters"][0]
    return cluster["ServerlessV2ScalingConfiguration"]["MinCapacity"]


def wait_for_idle(after: datetime, idle: float) -> datetime:
    """Block until nobody is connected and capacity is back at the idle level for two minutes. Returns when it got there.

    A flat line is not enough: on the way down, capacity rests on a plateau for minutes with nobody connected."""
    while True:
        now = datetime.now(timezone.utc)
        acu = [p for p in metric("ServerlessDatabaseCapacity", after, now) if p[0] > after][-2:]
        users = [p for p in metric("DatabaseConnections", after, now) if p[0] > after][-2:]
        if len(acu) == len(users) == 2 and all(v <= idle + 0.1 for _, v in acu) and all(v == 0 for _, v in users):
            return acu[0][0]
        if now - after > timedelta(minutes=45):
            raise TimeoutError(f"Aurora did not return to {idle} ACU. Close any open SQL sessions, the query editor included.")
        time.sleep(15)


def measure(name: str) -> dict:
    kind, cfg, uses_aurora = RUNS[name]
    if uses_aurora:
        idle = idle_level()
        wait_for_idle(datetime.now(timezone.utc) - timedelta(minutes=5), idle)
    r = run_glue(**cfg) if kind == "glue" else run_task(**cfg)
    r.pop("log", None)
    r.update(name=name, wall_s=round((r["end"] - r["start"]).total_seconds()), acu_s=0.0, acu_peak=0.0, aurora_usd=0.0)
    if uses_aurora:
        settled = wait_for_idle(r["end"], idle)
        window = metric("ServerlessDatabaseCapacity", r["start"].replace(second=0, microsecond=0), settled + timedelta(minutes=1))
        r["acu_idle"] = idle
        r["tail_s"] = round((settled - r["end"]).total_seconds())
        r["acu_s"] = round(sum(max(0, v - idle) * 60 for _, v in window), 1)
        r["acu_peak"] = max((v for _, v in window), default=0)
        r["aurora_usd"] = r["acu_s"] / 3600 * PRICE["aurora_acu_hour"]
    r["total_usd"] = r["job_usd"] + r["aurora_usd"]
    r["start"], r["end"] = r["start"].isoformat(), r["end"].isoformat()
    with RESULTS.open("a") as f:
        f.write(json.dumps(r) + "\n")
    print(f"{name:24} work={r['work_s']}s billed={r['billed_s']}s job=${r['job_usd']:.4f} aurora=${r['aurora_usd']:.4f}", flush=True)
    return r


def summary() -> None:
    rows: dict[str, list[dict]] = {}
    for line in RESULTS.read_text().splitlines():
        r = json.loads(line)
        rows.setdefault(r["name"], []).append(r)
    mid = lambda rs, k: statistics.median(r[k] for r in rs)
    print("| Run | Size | Runs | Work (s) | Billed (s) | Job cost | Peak ACU | Aurora cost | Total per run |")
    print("|---|---|---|---|---|---|---|---|---|")
    for name in RUNS:
        if rs := rows.get(name):
            print(f"| {name} | {rs[0]['size']} | {len(rs)} | {mid(rs, 'work_s'):.1f} | {mid(rs, 'billed_s'):.0f} | ${mid(rs, 'job_usd'):.4f} "
                  f"| {mid(rs, 'acu_peak'):.1f} | ${mid(rs, 'aurora_usd'):.4f} | ${mid(rs, 'total_usd'):.4f} |")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["seed", "verify", "summary", "all", "on-aurora", *RUNS])
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--orders", type=int, default=12_000_000)
    args = p.parse_args()
    if args.what == "summary":
        return summary()
    if args.what in ("seed", "verify"):
        task, cmd = ("SeedTaskDef", ["seed", "--orders", str(args.orders)]) if args.what == "seed" else ("DuckdbTaskDef", ["verify"])
        print("\n".join(run_task(task, cmd)["log"]))
        return
    names = {"all": list(RUNS), "on-aurora": [n for n in RUNS if RUNS[n][2]]}.get(args.what, [args.what])
    on_aurora = [n for n in names if RUNS[n][2]]
    s3_only = [n for n in names if not RUNS[n][2]]
    # S3-only runs share nothing, so they go in parallel. Aurora runs go one at a time or their ACUs would mix.
    with ThreadPoolExecutor(4) as pool:
        side = [pool.submit(lambda n=n: [measure(n) for _ in range(args.repeat)]) for n in s3_only]
        for _ in range(args.repeat):
            for n in on_aurora:
                measure(n)
        [f.result() for f in side]


if __name__ == "__main__":
    main()
