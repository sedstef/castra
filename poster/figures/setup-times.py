#!/usr/bin/env python3
"""Print the median duration per setup phase of a benchmark (runs.jsonl) as CSV."""
import json
import statistics
import sys

with open(sys.argv[1]) as f:
    runs = [json.loads(line) for line in f if line.strip()]
# same selection as eval/results/*/summary.md: no warm-up, no failed runs
runs = [r for r in runs if r["ok"] and r["run"] != "warmup"]
if not runs:
    sys.exit("no successful measured runs")

print("pos,phase,seconds,label")
for pos, phase in enumerate(runs[0]["setup"]["phases"]):
    seconds = statistics.median(r["setup"]["phases"][phase] for r in runs)
    minutes, rest = divmod(round(seconds), 60)
    print(f"{pos},{phase},{seconds:.1f},{minutes}:{rest:02d}")
