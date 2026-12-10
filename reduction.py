"""Deterministic reduction of committed results with completeness checks."""
import json
import math
from pathlib import Path
from .outputs import committed


def reduce_results(partitions, job):
    grouped = {}
    ids = [p.identity for p in partitions]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate partitions in plan")
    for partition in sorted(partitions, key=lambda p: p.identity):
        commit = committed(job["output"], job["run_id"], partition.identity)
        if commit is None:
            raise RuntimeError(f"Partition not committed: {partition.identity}")
        with (Path(job["output"]) / job["run_id"] / commit["result"]).open() as source:
            result = json.load(source)
        if (result["processed"] != partition.size or result["dataset"] != partition.dataset
                or result["partition_id"] != partition.identity):
            raise RuntimeError("Partition result identity/count mismatch")
        if set(result["histograms"]) != set(job["variations"]):
            raise RuntimeError("Partition variation schema mismatch")
        grouped.setdefault(partition.dataset, []).append(result)
    output = {}
    for dataset, rows in grouped.items():
        histograms = {}
        for variation in job["variations"]:
            hs = [row["histograms"][variation] for row in rows]
            if any(h["edges"] != job["edges"] for h in hs):
                raise RuntimeError("Histogram edge mismatch")
            n = len(job["edges"]) - 1
            if any(len(h["sumw"]) != n or len(h["sumw2"]) != n for h in hs):
                raise RuntimeError("Histogram bin count mismatch")
            histograms[variation] = {
                "edges": job["edges"], "count": sum(h["count"] for h in hs),
                **{key: [math.fsum(h[key][i] for h in hs) for i in range(n)]
                   for key in ("sumw", "sumw2")},
                **{key: math.fsum(h[key] for h in hs) for key in
                   ("underflow", "overflow", "underflow2", "overflow2")}}
        output[dataset] = {"processed": sum(row["processed"] for row in rows),
                           "histograms": histograms,
                           "task_seconds": math.fsum(row["seconds"] for row in rows)}
    return output
