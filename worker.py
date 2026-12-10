"""Dask task boundary: one process-local compiled RDF graph per partition."""
import json
import resource
import time
import threading

from .config import resolve_column, selection_columns, validate_variation
from .outputs import attempt_directory, committed, publish
from .runtime import doubles, initialize, strings

_execution_lock = threading.Lock()


def run_partition(partition, job):
    # Also protects users who connect a Gateway cluster with several Dask threads.
    # This lock never wraps Dask communication, only the ROOT execution itself.
    with _execution_lock:
        from .cli import source_digest
        if source_digest() != job["backend_digest"]:
            raise RuntimeError("Worker Python backend differs from submitted code")
        existing = committed(job["output"], job["run_id"], partition.identity)
        if existing:
            return existing
        start = time.perf_counter()
        ROOT = initialize(job["library"], job["rdf_threads"], job["library_digest"])
        cpp = ROOT.copperhead.rdf
        cpp.validate_file(partition.file, partition.tree, partition.entries, partition.uuid)
        source = cpp.make_source(partition.file, partition.tree, partition.begin, partition.end)
        fields = {str(x) for x in source.GetColumnNames()}
        histograms = {}
        for variation in job["variations"]:
            validate_variation(fields, variation)
            shape = "nominal" if variation.startswith("wgt_") else variation
            weight = "wgt_nominal" if not variation.startswith("wgt_") else variation
            if weight not in fields:
                raise KeyError(f"Required weight branch missing: {weight}")
            cols = selection_columns(fields, job["selection"], shape)
            selection = cpp.Selection()
            for name, value in job["selection"].items():
                setattr(selection, name, value)
            node = cpp.select_skim(source, selection, strings(ROOT, cols))
            value = resolve_column(fields, job["observable"], shape)
            h = cpp.histogram(node, value, weight, doubles(ROOT, job["edges"]))
            histograms[variation] = {"edges": list(h.edges), "sumw": list(h.sumw),
                "sumw2": list(h.sumw2), "count": int(h.count),
                **{key: float(getattr(h, key)) for key in
                   ("underflow", "overflow", "underflow2", "overflow2")}}
        elapsed = time.perf_counter() - start
        result = {"partition_id": partition.identity, "dataset": partition.dataset,
                  "processed": partition.size, "histograms": histograms,
                  "seconds": elapsed, "maxrss_native": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  "root_version": cpp.root_version(), "metadata": json.loads(partition.metadata_json)}
        attempt = attempt_directory(job["output"], job["run_id"], partition.identity)
        return publish(job["output"], job["run_id"], partition.identity, attempt, result)
