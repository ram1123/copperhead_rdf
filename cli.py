"""Run with python -m copperhead_rdf; production stage1 remains coverage-gated."""
import argparse
import json
import math
from pathlib import Path
import platform
import time

from .partitions import fingerprint, plan
from .runtime import file_digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("plan", help="Inspect exact prestage entry partitions without ROOT")
    p.add_argument("manifest")
    p.add_argument("--chunk-size", type=int, default=250_000)
    p.add_argument("--datasets", nargs="+")
    run = commands.add_parser("skim-hist", help="Experimental corrected ROOT skim histogram runner")
    run.add_argument("manifest")
    run.add_argument("--library", required=True)
    run.add_argument("--output", required=True)
    run.add_argument("--chunk-size", type=int, default=250_000)
    run.add_argument("--datasets", nargs="+")
    run.add_argument("--observable", default="dimuon_mass")
    run.add_argument("--edges", type=float, nargs="+", required=True)
    run.add_argument("--variations", nargs="+", default=["nominal"])
    run.add_argument("--category", choices=["nocat", "bJetVeto", "vbf", "ggh"], default="vbf")
    run.add_argument("--region", choices=["z-peak", "h-peak", "h-sidebands", "signal", "full"], default="h-peak")
    run.add_argument("--eta-region", default="all")
    run.add_argument("--vh-veto", action="store_true")
    run.add_argument("--rdf-threads", type=int, default=1)
    run.add_argument("--executor", choices=["serial", "local", "gateway"], default="serial")
    run.add_argument("--workers", type=int, default=2)
    run.add_argument("--memory-limit", default="4 GiB")
    run.add_argument("--cluster-index", type=int, default=0)
    run.add_argument("--max-in-flight", type=int, default=32)
    run.add_argument("--retries", type=int, default=2)
    stage1 = commands.add_parser("stage1", help="Report unsupported NanoAOD migration coverage")
    stage1.add_argument("--year", required=True)
    stage1.add_argument("--nano-version", type=int, required=True)
    stage1.add_argument("--switches-yaml", default="configs/switches/switches_official.yaml")
    stage1.add_argument("--yaml", required=True)
    args = parser.parse_args(argv)
    if args.command == "stage1":
        from .config import require_stage1_coverage
        try:
            require_stage1_coverage({"year": args.year, "NanoAODv": args.nano_version,
                                    "switches_yaml": args.switches_yaml, "dataset_yaml": args.yaml})
        except NotImplementedError as error:
            parser.error(str(error))
    with open(args.manifest) as source:
        manifest = json.load(source)
    partitions = plan(manifest, args.chunk_size, args.datasets)
    if not partitions:
        parser.error("Manifest selection contains no events")
    if args.command == "plan":
        print(json.dumps({"partitions": len(partitions), "events": sum(p.size for p in partitions),
                          "smallest": min(p.size for p in partitions),
                          "largest": max(p.size for p in partitions),
                          "plan_hash": fingerprint([p.identity for p in partitions])}, indent=2))
        return
    if args.rdf_threads < 1 or args.workers < 1 or args.max_in_flight < 1 or args.retries < 0:
        parser.error("Invalid worker, threading, or scheduling configuration")
    if len(args.edges) < 2 or any(not math.isfinite(x) for x in args.edges) or any(
            a >= b for a, b in zip(args.edges, args.edges[1:])):
        parser.error("Edges must be finite and strictly increasing")
    if len(set(args.variations)) != len(args.variations) or "nominal" not in args.variations:
        parser.error("Variations must be unique and include nominal")
    if args.executor == "local" and args.rdf_threads != 1:
        parser.error("Local process workers currently require --rdf-threads 1")
    job = {"library": str(Path(args.library).resolve(strict=True)),
           "library_digest": file_digest(args.library), "rdf_threads": args.rdf_threads,
           "output": str(Path(args.output).resolve()), "observable": args.observable,
           "edges": args.edges, "variations": args.variations,
           "selection": {"category": args.category, "region": args.region,
                         "eta_region": args.eta_region, "vh_veto": args.vh_veto},
           "scope": "experimental-corrected-skim-hist", "schema_version": 1,
           "platform": platform.platform(), "backend_digest": source_digest(),
           "plan": [p.identity for p in partitions]}
    job["run_id"] = fingerprint({k: v for k, v in job.items() if k not in {"output", "library"}})
    start = time.perf_counter()
    from .executor import execute_dask, execute_local
    if args.executor == "serial":
        execute_local(partitions, job)
    else:
        from modules.dask_utils import get_dask_client
        client = get_dask_client(use_gateway=args.executor == "gateway", n_workers=args.workers,
                                 threads_per_worker=1, memory_limit=args.memory_limit,
                                 cluster_index=args.cluster_index)
        try:
            execute_dask(client, partitions, job, args.max_in_flight, args.retries)
        finally:
            client.close()
    from .reduction import reduce_results
    from .outputs import write_json
    result = {"job": job, "datasets": reduce_results(partitions, job),
              "wall_seconds": time.perf_counter() - start}
    # Immutable per-execution report avoids overwriting a previous benchmark on resume.
    import uuid
    destination = Path(job["output"]) / job["run_id"] / f"summary-{uuid.uuid4().hex}.json"
    write_json(destination, result)
    print(destination)


def source_digest():
    root = Path(__file__).resolve().parent
    return fingerprint({str(p.relative_to(root)): file_digest(p)
                        for p in sorted(root.rglob("*.py")) if "build" not in p.parts})


if __name__ == "__main__":
    main()
