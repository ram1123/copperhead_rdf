import copy
from pathlib import Path
import tempfile
import unittest

from copperhead_rdf.config import require_stage1_coverage, selection_columns, validate_variation
from copperhead_rdf.outputs import attempt_directory, committed, publish
from copperhead_rdf.partitions import plan
from copperhead_rdf.reduction import reduce_results
from copperhead_rdf.validation.compare import compare_histograms


def manifest(steps=None):
    return {"DY": {"metadata": {"sumGenWgts": 123.5, "fraction": .5}, "files": {
        "root://host/file.root": {"num_entries": 100, "object_path": "Events", "uuid": "uuid",
                                  "steps": [[10, 20], [50, 100]] if steps is None else steps}}}}


class PartitionTests(unittest.TestCase):
    def test_exact_selected_coverage_and_balance(self):
        parts = plan(manifest(), 16)
        self.assertEqual(sum(p.size for p in parts), 60)
        entries = [i for p in parts for i in range(p.begin, p.end)]
        self.assertEqual(entries, list(range(10, 20)) + list(range(50, 100)))
        self.assertLessEqual(max(p.size for p in parts), 16)
        self.assertEqual(parts, plan(manifest(), 16))
        self.assertEqual(len({p.identity for p in parts}), len(parts))

    def test_empty_steps_mean_no_events(self):
        self.assertEqual(plan(manifest([])), [])

    def test_invalid_ranges(self):
        for ranges in ([[0, 10], [9, 20]], [[-1, 2]], [[0, 101]], [[20, 20]]):
            with self.assertRaises(ValueError):
                plan(manifest(ranges))

    def test_metadata_affects_identity(self):
        a = manifest()
        b = copy.deepcopy(a)
        b["DY"]["metadata"]["sumGenWgts"] = 999
        self.assertNotEqual(plan(a)[0].identity, plan(b)[0].identity)

    def test_unknown_dataset(self):
        with self.assertRaises(ValueError):
            plan(manifest(), datasets=["missing"])


class CoverageTests(unittest.TestCase):
    def test_unknown_variations_cannot_duplicate_nominal(self):
        for variation in ("madeup_up", "wgt_missing_up", "nonsense"):
            with self.assertRaises(KeyError):
                validate_variation({"dimuon_mass", "wgt_nominal"}, variation)
        validate_variation({"jet1_pt_Total_up"}, "Total_up")

    def test_stage1_cannot_silently_fallback(self):
        with self.assertRaisesRegex(NotImplementedError, "not implemented"):
            require_stage1_coverage({"switches": {}})

    def test_required_shape_columns_and_unused_inputs(self):
        selection = {"category": "nocat", "eta_region": "all"}
        columns = selection_columns({"dimuon_mass"}, selection, "nominal")
        self.assertEqual(columns, ["dimuon_mass"] + [""] * 10)
        with self.assertRaises(KeyError):
            selection_columns({"dimuon_mass"}, {"category": "vbf"}, "nominal")


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name
        self.part = plan(manifest([[0, 10]]))[0]
        self.job = {"output": self.root, "run_id": "run", "variations": ["nominal"], "edges": [0., 1., 2.]}
        self.hist = {"edges": [0., 1., 2.], "sumw": [2., -1.], "sumw2": [4., 1.],
                     "count": 2, "underflow": 0., "overflow": 0., "underflow2": 0., "overflow2": 0.}
        self.result = {"dataset": "DY", "processed": 10, "partition_id": self.part.identity,
                       "histograms": {"nominal": self.hist}, "seconds": 1.}

    def publish(self, result=None):
        attempt = attempt_directory(self.root, "run", self.part.identity)
        return publish(self.root, "run", self.part.identity, attempt, result or self.result)

    def test_retry_dedup_and_complete_reduction(self):
        first = self.publish()
        self.assertEqual(first, self.publish())
        result = reduce_results([self.part], self.job)
        self.assertEqual(result["DY"]["processed"], 10)
        self.assertEqual(result["DY"]["histograms"]["nominal"]["sumw"], [2., -1.])
        self.assertEqual(result["DY"]["histograms"]["nominal"]["count"], 2)

    def test_divergent_retry_is_rejected(self):
        self.publish()
        different = copy.deepcopy(self.result)
        different["histograms"]["nominal"]["sumw"][0] = 99
        with self.assertRaisesRegex(RuntimeError, "different physics"):
            self.publish(different)

    def test_corruption_is_rejected(self):
        record = self.publish()
        path = Path(self.root) / "run" / record["result"]
        path.write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            committed(self.root, "run", self.part.identity)

    def test_missing_and_duplicate_partitions_are_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "not committed"):
            reduce_results([self.part], self.job)
        self.publish()
        with self.assertRaises(ValueError):
            reduce_results([self.part, self.part], self.job)

    def test_comparator_rejects_schema_and_variance_changes(self):
        reference = {"datasets": {"DY": {"processed": 10, "histograms": {"nominal": self.hist}}}}
        self.assertEqual(compare_histograms(reference, reference), [])
        candidate = copy.deepcopy(reference)
        candidate["datasets"]["DY"]["histograms"]["nominal"]["sumw2"][0] += 1
        self.assertTrue(compare_histograms(reference, candidate))
        candidate["datasets"]["DY"]["histograms"]["nominal"]["sumw"][0] = float("nan")
        self.assertTrue(compare_histograms(reference, candidate))


if __name__ == "__main__":
    unittest.main()
