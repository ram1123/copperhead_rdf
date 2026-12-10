"""Compare committed histogram summaries or stage1 Parquet with event-aligned branches."""
import argparse
import json
import math


def compare_histograms(reference, candidate, rtol=1e-6, atol=1e-10):
    errors = []
    a, b = reference["datasets"], candidate["datasets"]
    if set(a) != set(b):
        errors.append("Dataset names differ")
    for dataset in sorted(set(a) & set(b)):
        if a[dataset]["processed"] != b[dataset]["processed"]:
            errors.append(f"{dataset}: processed count differs")
        ah, bh = a[dataset]["histograms"], b[dataset]["histograms"]
        if set(ah) != set(bh):
            errors.append(f"{dataset}: variation names differ")
        for variation in sorted(set(ah) & set(bh)):
            x, y = ah[variation], bh[variation]
            prefix = f"{dataset}/{variation}"
            for key in ("edges", "count"):
                if x[key] != y[key]:
                    errors.append(f"{prefix}: {key} differs")
            for key in ("sumw", "sumw2", "underflow", "overflow", "underflow2", "overflow2"):
                xs = x[key] if isinstance(x[key], list) else [x[key]]
                ys = y[key] if isinstance(y[key], list) else [y[key]]
                if len(xs) != len(ys) or any(not math.isfinite(v) for v in xs + ys) or any(
                        not math.isclose(v, w, rel_tol=rtol, abs_tol=atol) for v, w in zip(xs, ys)):
                    errors.append(f"{prefix}: {key} differs")
    return errors


def compare_parquet(reference, candidate, rtol=1e-6, atol=1e-10):
    import awkward as ak
    import numpy as np
    a, b = ak.from_parquet(reference), ak.from_parquet(candidate)
    errors = []
    if set(a.fields) != set(b.fields):
        errors.append(f"Branch schema differs: {sorted(set(a.fields) ^ set(b.fields))}")
    # Include run/lumi where available; never silently align on row order.
    keys = [name for name in ("run", "luminosityBlock", "event") if name in a.fields and name in b.fields]
    if "event" not in keys:
        raise ValueError("Both outputs must contain event identity")
    def align(array):
        identities = np.rec.fromarrays([ak.to_numpy(array[k]) for k in keys], names=keys)
        if len(np.unique(identities)) != len(identities):
            raise ValueError("Duplicate event identities: compare one dataset at a time")
        order = np.argsort(identities)
        return array[order], identities[order]
    a, ka = align(a)
    b, kb = align(b)
    if not np.array_equal(ka, kb):
        return errors + ["Selected event identities differ"]
    for field in sorted(set(a.fields) & set(b.fields)):
        # Structural comparison includes dtype, option masks and jagged multiplicities.
        if str(ak.type(a[field])) != str(ak.type(b[field])):
            errors.append(f"{field}: dtype/structure differs")
            continue
        la, lb = ak.to_list(a[field]), ak.to_list(b[field])
        def equal(x, y):
            if isinstance(x, list):
                return isinstance(y, list) and len(x) == len(y) and all(equal(i, j) for i, j in zip(x, y))
            if x is None or y is None:
                return x is y
            if isinstance(x, float):
                return (math.isnan(x) and math.isnan(y)) or math.isclose(x, y, rel_tol=rtol, abs_tol=atol)
            return x == y
        if not equal(la, lb):
            errors.append(f"{field}: values differ")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    parser.add_argument("--format", choices=["histogram", "parquet"], default="histogram")
    parser.add_argument("--rtol", type=float, default=1e-6)
    parser.add_argument("--atol", type=float, default=1e-10)
    args = parser.parse_args()
    if args.rtol < 0 or args.atol < 0:
        parser.error("Tolerances must be nonnegative")
    if args.format == "histogram":
        with open(args.reference) as source:
            a = json.load(source)
        with open(args.candidate) as source:
            b = json.load(source)
        errors = compare_histograms(a, b, args.rtol, args.atol)
    else:
        errors = compare_parquet(args.reference, args.candidate, args.rtol, args.atol)
    print(json.dumps({"passed": not errors, "differences": errors}, indent=2))
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
