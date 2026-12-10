# Compiled RDataFrame backend: experimental migration

**This is an incomplete migration, not a production replacement for Coffea.**
The `stage1` command fails explicitly. It does not fall back to Coffea, use unit
corrections, or claim physics parity. The existing analysis is unchanged.

Implemented: optimized native physics primitives; compiled scalar-skim category
graph; bounded entry sources using ROOT 6.32 `RDatasetSpec::WithGlobalRange`;
weighted histograms with flow bins; shared-library dictionary; deterministic
prestage partition planning; serial/local/Gateway dispatch; once-per-process
initialization; retry-safe manifest publication; completeness-checked reduction;
event-aligned Parquet and histogram comparison tools.

## Build

Use the same Linux ROOT/compiler/Python environment as the Gateway workers.
The repository analysis environment pins ROOT 6.32.2; do not build the library
against the separate Combine ROOT installation. No `-march=native` or fast-math
flags are used. ROOT dictionaries, PCM and rootmap must accompany the library.

```sh
cmake -S copperhead_rdf -B copperhead_rdf/build -DCMAKE_BUILD_TYPE=Release
cmake --build copperhead_rdf/build --parallel 2
ctest --test-dir copperhead_rdf/build --output-on-failure
python -m unittest discover -s copperhead_rdf/tests -p 'test_*.py' -v
```

Physics primitives also build without ROOT:

```sh
cmake -S copperhead_rdf -B copperhead_rdf/build-physics -DCOPPERHEAD_WITH_ROOT=OFF
cmake --build copperhead_rdf/build-physics
ctest --test-dir copperhead_rdf/build-physics --output-on-failure
```

## Supported runner scope

`skim-hist` reads **already corrected scalar ROOT skims**, not NanoAOD or the
existing Parquet files. It supports the default kinematic production categories,
mass windows, jet eta regions, and optional VH veto. It does not implement
sample-dependent DY stitching/filter-study cuts, transformer selection, or
model inference. Do not use it to replace the existing stage2 runner.

The prestage-shaped JSON must describe the actual scalar ROOT inputs, with
their real entry counts and UUIDs. Selected `steps` are honored exactly; empty
steps select no entries. Files are never mixed across dataset metadata.

```sh
python -m copperhead_rdf plan input-skims.json --chunk-size 250000
python -m copperhead_rdf skim-hist input-skims.json \
  --library copperhead_rdf/build/libcopperhead_rdf.so \
  --output /shared/results/rdf-validation --executor serial \
  --category vbf --region h-peak --eta-region all \
  --observable dimuon_mass --edges 110 115 120 125 130 135 150
```

Use `.dylib` on macOS. `--executor gateway` connects to an existing cluster using
`modules.dask_utils`. It does not resize or shut down the user's cluster.
The repository, library/PCM, input credentials and shared output must be visible
on every worker. Artifacts are checksummed; run IDs include code, configuration
and the complete partition plan.

Default: one Dask process task at a time, ROOT IMT disabled. A process-local lock
also protects accidental multi-thread Dask worker configurations. For Gateway
IMT, set `--rdf-threads N` and configure each worker's `RDF_CORES` resource to
its actual CPU allocation. Do not treat Dask `nthreads` as a CPU allocation.
The ROOT plugin initializes newly scaled workers as well as existing ones.
Inference/BLAS environment thread counts are capped before ROOT import.

The output requires shared POSIX storage supporting atomic hard links. Each
attempt writes immutable files; one commit per partition wins atomically. Resume
uses only validated committed files. Uncommitted attempts remain for inspection;
cleanup is intentionally separate. Compact result JSON contains histograms and
counts, never ROOT objects or event arrays. Summaries preserve negative weights,
sumw2 and flow bins and reduce in a stable partition order.

## Validation and benchmarking

```sh
python -m copperhead_rdf.validation.compare reference.json candidate.json
python -m copperhead_rdf.validation.compare coffea.parquet rdf.parquet --format parquet
```

Compare one dataset at a time. The Parquet comparator aligns event identities,
rejects duplicates, checks branch types, missingness, nesting and numerical
values. Histogram counts/edges are exact; floating values use configurable
tolerances. Timing and peak RSS are diagnostic metadata; cached resumes are
not valid fresh-run benchmarks. Use distinct empty output directories for fresh
runs and compare matched resources, files, cuts and outputs.

## Remaining migration work

| Area | Status |
|---|---|
| Native P4, muon mask/sorting, mass/eta/category predicates, weight products | Implemented; primitive tests only |
| Compiled scalar-skim RDF graph, range source, histograms | Implemented; runtime validation pending |
| Python scheduling, partition commits, reduction | Implemented; unit tests; real Gateway validation pending |
| NanoAOD beam constraint, Rochester/ScaRe, FSR, geofit, trigger matching | Not integrated |
| Electron veto, event flags, lumi masks, HEM, veto maps | Not integrated |
| JEC/JER recipes, jet cleaning, b-tagging, soft activity, alternative pairs | Not integrated |
| correctionlib/lookup weights, PDF/STXS/PS/LHE normalization | Not integrated |
| PU/Z-pT DNN, symbolic kernels, ggH/VBF/transformer inference | Not integrated |
| Full systematic dependency registry and stage1 output schema | Not implemented |
| Compatible Parquet writer, cutflow JSON/NPZ and processed-lumi output | Not implemented |
| Existing stage2 histogram pickle adapter and stage3 differential validation | Not implemented |
| Coffea/RDF end-to-end sample-slice verification and scaling benchmarks | Not run |

Full implementation must preserve `src/copperhead_processor.py` operation order,
`modules/selection.py` boundaries and recipes, `modules/systematics.py` column
resolution and existing reference cutflow semantics. Production stage1 must stay
disabled until these entries are completed and matched-input validation passes.

### Local verification on 2026-12-10

The standalone C++ physics build and CTest passed; 13 Python orchestration tests
passed. Both the ROOT graph and synthetic graph-test sources compiled against
the installed ROOT 6.32.06 headers. A real prestage manifest was partitioned
without reading event files.

The full dictionary build and PyROOT runtime were blocked by the installed
Homebrew ROOT referring to the missing `MacOSX15.sdk` and incompatible cached
Cling modules after a compiler/SDK upgrade. No system installation was modified.
The serial/IMT ROOT tests, Parquet comparisons, Gateway execution and physics
equivalence benchmarks have **not** passed or been established.
