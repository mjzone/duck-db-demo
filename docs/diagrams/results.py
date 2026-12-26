"""Charts built from bench/results.jsonl, so the pictures always match the measurements."""
import json
import statistics
from pathlib import Path

from draw import Canvas, INK, MUTED

JOB, DB, AXIS = "#257de0", "#f47230", "#c5ccd5"
GROUPS = [
    ("Data in S3", [
        ("glue-s3-10w", "Glue, 10 workers"), ("glue-s3-2w", "Glue, 2 workers"), ("duckdb-s3", "DuckDB on Fargate"),
        ("aurora-analytics-cold", "aurora_analytics, first read"), ("aurora-analytics-warm", "aurora_analytics, cached")]),
    ("Data in Aurora tables", [
        ("glue-aurora-10w", "Glue, 10 workers"), ("glue-aurora-2w", "Glue, 2 workers"),
        ("duckdb-aurora", "DuckDB on Fargate"), ("aurora-sql", "Plain SQL in Aurora")]),
]


def load() -> dict[str, dict]:
    rows: dict[str, list[dict]] = {}
    for line in (Path(__file__).parents[2] / "bench" / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        rows.setdefault(r["name"], []).append(r)
    keys = ("work_s", "wall_s", "job_usd", "aurora_usd", "total_usd")
    return {n: {k: statistics.median(r[k] for r in rs) for k in keys} | {"runs": len(rs)} for n, rs in rows.items()}


def bars(name, unit, series, fmt, legend=None):
    """series: list of (color, function(row) -> value); several series are stacked."""
    data = load()
    top = max(sum(f(data[k]) for _, f in series) for _, g in GROUPS for k, _ in g if k in data)
    x0, x1, row_h, bar = 265, 900, 40, 22
    height = 78 + sum(44 + row_h * sum(k in data for k, _ in g) for _, g in GROUPS)
    c = Canvas(1000, height)
    scale = (x1 - x0) / top
    c.text(970, 36, unit, 15, MUTED, anchor="end")
    if legend:
        x = 30
        for (color, _), label in zip(series, legend):
            c.items.append(f'<rect x="{x}" y="24" width="14" height="14" rx="3" fill="{color}"/>')
            c.text(x + 21, 36, label, 15, MUTED)
            x += 50 + len(label) * 7.6
    y = 52
    c.items.append(f'<line x1="{x0}" y1="{y}" x2="{x0}" y2="{height - 14}" stroke="{AXIS}" stroke-width="1.5"/>')
    for group, rows in GROUPS:
        y += 28
        c.text(30, y, group, 16, INK, 700)
        y += 16
        for key, label in rows:
            if key not in data:
                continue
            c.text(x0 - 12, y + 22, label, 16, INK, anchor="end")
            x = x0
            for color, f in series:
                w = max(f(data[key]) * scale - (2 if len(series) > 1 else 0), 0)
                if w > 0.5:
                    c.items.append(f'<rect x="{x:.1f}" y="{y + 5}" width="{w:.1f}" height="{bar}" rx="3" fill="{color}"/>')
                x += f(data[key]) * scale
            c.text(x + 8, y + 22, fmt(sum(f(data[key]) for _, f in series)), 16, INK, 600)
            y += row_h
    c.save(name)


if __name__ == "__main__":
    bars("04-cost", "US dollars per 1,000 runs",
         [(JOB, lambda r: r["job_usd"] * 1000), (DB, lambda r: r["aurora_usd"] * 1000)], lambda v: f"${v:,.0f}" if v >= 1 else f"${v:.2f}",
         ["The job itself (Glue or Fargate)", "Extra Aurora capacity it caused"])
    bars("05-time", "seconds per run, start-up included", [(JOB, lambda r: r["wall_s"])], lambda v: f"{v:,.0f} s")
