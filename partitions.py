"""Deterministic partition planning; never expand selected prestage intervals."""
from dataclasses import asdict, dataclass
import hashlib
import json


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Partition:
    dataset: str
    file: str
    tree: str
    begin: int
    end: int
    entries: int
    uuid: str
    metadata_json: str

    @property
    def identity(self):
        return fingerprint(asdict(self))

    @property
    def size(self):
        return self.end - self.begin


def plan(manifest, chunk_size=250_000, datasets=None):
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    selected = set(datasets) if datasets else set(manifest)
    if selected - set(manifest):
        raise ValueError(f"Unknown datasets: {sorted(selected - set(manifest))}")
    parts = []
    for dataset in sorted(selected):
        sample = manifest[dataset]
        metadata = json.dumps(sample.get("metadata", {}), sort_keys=True, allow_nan=False)
        for path, info in sorted(sample["files"].items()):
            entries = info.get("num_entries", info.get("numentries"))
            if not isinstance(entries, int) or entries < 0:
                raise ValueError(f"Missing/invalid entry count: {path}")
            ranges = info.get("steps")
            if ranges is None:
                ranges = [[0, entries]] if entries else []
            previous = 0
            for begin, end in sorted(ranges):
                if not (isinstance(begin, int) and isinstance(end, int)
                        and previous <= begin < end <= entries):
                    raise ValueError(f"Overlapping/invalid interval {begin}:{end}: {path}")
                previous = end
                # Redistribute each permitted range evenly, avoiding a tiny tail task.
                n = (end - begin + chunk_size - 1) // chunk_size
                for i in range(n):
                    lo = begin + (end - begin) * i // n
                    hi = begin + (end - begin) * (i + 1) // n
                    parts.append(Partition(dataset, path, info.get("object_path", "Events"),
                                           lo, hi, entries, info.get("uuid", ""), metadata))
    return parts
