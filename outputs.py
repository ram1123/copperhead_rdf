"""Attempt-isolated writes with atomic manifest publication on shared POSIX storage."""
import json
import os
from pathlib import Path
import uuid

from .partitions import fingerprint


def write_json(path, value):
    with open(path, "x", encoding="utf-8") as target:
        json.dump(value, target, sort_keys=True, allow_nan=False)
        target.flush()
        os.fsync(target.fileno())


def committed(root, run_id, partition_id):
    path = Path(root) / run_id / "commits" / f"{partition_id}.json"
    if not path.exists():
        return None
    with path.open() as source:
        record = json.load(source)
    if record["run_id"] != run_id or record["partition_id"] != partition_id:
        raise RuntimeError(f"Commit identity mismatch: {path}")
    payload = Path(root) / run_id / record["result"]
    if not payload.is_file():
        raise RuntimeError(f"Committed payload missing: {payload}")
    from .runtime import file_digest
    if file_digest(payload) != record["checksum"]:
        raise RuntimeError(f"Committed payload checksum mismatch: {payload}")
    return record


def attempt_directory(root, run_id, partition_id):
    path = Path(root) / run_id / "attempts" / partition_id / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=False)
    return path


def publish(root, run_id, partition_id, attempt, result):
    from .runtime import file_digest
    base = Path(root) / run_id
    result_path = attempt / "result.json"
    write_json(result_path, result)
    record = {"run_id": run_id, "partition_id": partition_id,
              "result": str(result_path.relative_to(base)), "checksum": file_digest(result_path)}
    proposal = attempt / "commit.json"
    write_json(proposal, record)
    destination = base / "commits" / f"{partition_id}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Atomic create-if-absent: concurrent speculative attempts cannot overwrite a winner.
        os.link(proposal, destination)
    except FileExistsError:
        winner = committed(root, run_id, partition_id)
        with (base / winner["result"]).open() as source:
            previous = json.load(source)
        if fingerprint(previous["histograms"]) != fingerprint(result["histograms"]):
            raise RuntimeError("Retry produced a different physics result")
        return winner
    return record
