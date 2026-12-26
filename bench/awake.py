"""The same report, three ways to reach the same Aurora tables, while Aurora is already awake.

  python bench/awake.py

This compares speed only. For cost, use run.py: it waits for an idle Aurora before every run.
The order changes every round, so no setup always goes first.
"""
import json
from pathlib import Path

import run

NAMES = ["aurora-sql", "duckdb-aurora-pushdown", "duckdb-aurora"]
ROUNDS = 3


def go(name: str, round_no: int) -> None:
    r = run.run_task(**run.RUNS[name][1])
    print(round_no, name, r["work_s"], flush=True)
    if round_no:
        row = {"round": round_no, "name": name, "report_s": r["work_s"], "billed_s": r["billed_s"],
               "start": r["start"].isoformat(), "end": r["end"].isoformat()}
        with (Path(__file__).parent / "awake.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    go("aurora-sql", 0)  # wakes Aurora up, not recorded
    for i in range(ROUNDS):
        for name in NAMES[i:] + NAMES[:i]:
            go(name, i + 1)
