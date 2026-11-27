import unittest
from compare_reranking import indexed, summarize


def row(qid, value=None, status="KNOWN"):
    return {"question_id": qid, "at_k": {"5": {"metric_results": {"coverage": {
        "status": status, "value": value,
        "bounds": [value, value] if status == "KNOWN" else [0, 1] if status == "UNKNOWN" else None}}}}}


class ComparisonTests(unittest.TestCase):
    def test_unknown_is_not_zero_or_independent_denominator(self):
        a = indexed([row("a", 1), row("b", 0), row("c", 1)])
        b = indexed([row("a", 0), row("b", None, "UNKNOWN"), row("c", 1)])
        r = summarize(a, b, set(a), "5", "coverage")
        self.assertEqual(r["paired_count"], 2)
        self.assertEqual(r["before_mean"], 1)
        self.assertEqual(r["after_mean"], .5)
        self.assertEqual(r["losses"], ["a"])
        self.assertEqual(r["excluded"], ["b"])

    def test_equal_means_do_not_hide_opposite_changes(self):
        a = indexed([row("a", 0), row("b", 1)])
        b = indexed([row("a", 1), row("b", 0)])
        r = summarize(a, b, set(a), "5", "coverage")
        self.assertEqual(r["delta_mean"], 0)
        self.assertEqual(r["wins"], ["a"])
        self.assertEqual(r["losses"], ["b"])

    def test_failed_has_no_quality_bound(self):
        a = indexed([row("a", 1)])
        b = indexed([row("a", None, "FAILED")])
        r = summarize(a, b, set(a), "5", "coverage")
        self.assertIsNone(r["full_scope_delta_bounds"])
        self.assertIsNone(r["after_mean"])

    def test_duplicate_ids_rejected(self):
        with self.assertRaises(ValueError):
            indexed([row("a", 0), row("a", 1)])


if __name__ == "__main__":
    unittest.main()
