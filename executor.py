"""Bounded outer Dask scheduling; no distributed ROOT backend or graph serialization."""
from .runtime import initialize
from .worker import run_partition


def execute_local(partitions, job):
    return [run_partition(partition, job) for partition in partitions]


def execute_dask(client, partitions, job, max_in_flight=32, retries=2):
    from distributed import as_completed
    if max_in_flight < 1 or retries < 0:
        raise ValueError("Invalid scheduling limits")
    info = client.scheduler_info()["workers"]
    if not info:
        raise RuntimeError("No Dask workers available")
    # nthreads is scheduling capacity, not the SLURM CPU allocation. For IMT require
    # an explicit resource on each worker, rather than guessing available cores.
    resources = {"RDF_CORES": job["rdf_threads"]} if job["rdf_threads"] > 1 else None
    if resources and any(w.get("resources", {}).get("RDF_CORES", 0) < job["rdf_threads"]
                         for w in info.values()):
        raise RuntimeError("IMT requires RDF_CORES resources matching allocated CPUs on every worker")
    # Registering a plugin initializes current AND newly scaled workers.
    from distributed import WorkerPlugin

    class RDFPlugin(WorkerPlugin):
        def setup(self, worker):
            initialize(job["library"], job["rdf_threads"], job["library_digest"])

    client.register_plugin(RDFPlugin(), name=f"copperhead-rdf-{job['run_id']}")
    pending = as_completed()
    iterator = iter(partitions)

    def submit(partition):
        future = client.submit(run_partition, partition, job,
                               key=f"rdf-{job['run_id']}-{partition.identity}",
                               pure=False, retries=retries, resources=resources)
        pending.add(future)

    for _ in range(min(max_in_flight, len(partitions))):
        submit(next(iterator))
    results = []
    try:
        for future in pending:
            results.append(future.result())
            future.release()
            partition = next(iterator, None)
            if partition is not None:
                submit(partition)
    except BaseException:
        client.cancel(list(pending.futures))
        raise
    return results
