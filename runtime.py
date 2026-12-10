"""Process-local ROOT initialization; never pickle ROOT objects."""
import hashlib
import os
from pathlib import Path
import threading

_lock = threading.Lock()
_state = None


def file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def initialize(library, threads=1, expected_digest=None):
    global _state
    if threads < 1:
        raise ValueError("RDF thread count must be positive")
    library = str(Path(library).resolve(strict=True))
    digest = file_digest(library)
    if expected_digest and expected_digest != digest:
        raise RuntimeError("Worker library checksum differs from the submitted build")
    key = (os.getpid(), library, digest, threads)
    with _lock:
        if _state:
            if _state != key:
                raise RuntimeError("ROOT configuration changed inside a worker; restart the worker")
            import ROOT
            return ROOT
        # Set before importing ROOT or an inference engine.
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                     "NUMEXPR_NUM_THREADS"):
            os.environ[name] = "1"
        import ROOT
        if ROOT.gROOT.GetVersionInt() < 63200:
            raise RuntimeError("This backend requires ROOT >= 6.32")
        if threads == 1:
            ROOT.DisableImplicitMT()
        else:
            ROOT.EnableImplicitMT(threads)
        if ROOT.gSystem.Load(library) < 0:
            raise RuntimeError(f"Cannot load compiled backend: {library}")
        # Force dictionary lookup now so a missing PCM cannot fail halfway through a job.
        ROOT.copperhead.rdf.Selection()
        _state = key
        return ROOT


def strings(ROOT, values):
    out = ROOT.std.vector("string")()
    for value in values:
        out.push_back(value)
    return out


def doubles(ROOT, values):
    out = ROOT.std.vector("double")()
    for value in values:
        out.push_back(value)
    return out
