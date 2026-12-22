import itertools
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from source_failures import combine, describe, ranked, retry_seconds  # noqa: E402


class Failure(Exception):
    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class SourceFailuresTests(unittest.TestCase):
    def test_answer_does_not_depend_on_order_and_drops_nothing(self):
        failures = [("a", Failure(5, "down")), ("b", Failure(4, "slow down", "120")), ("c", Failure(4, "slow down too", "30"))]
        answers = {combine(list(order)) for order in itertools.permutations(failures)}
        self.assertEqual(answers, {(4, "b: slow down; c: slow down too; a: down", "120")})

    def test_ranked_order_matches_the_message(self):
        failures = [("b", Failure(5, "x")), ("c", Failure(4, "x")), ("a", Failure(5, "x"))]
        for order in itertools.permutations(failures):
            self.assertEqual([name for name, _ in ranked(list(order))], ["c", "a", "b"])

    def test_changed_source_outranks_outages_but_keeps_the_retry_time(self):
        failures = [("a", Failure(4, "slow down", "120")), ("b", Failure(6, "columns missing")), ("c", Failure(5, "down"))]
        self.assertEqual(combine(failures), (6, "b: columns missing; a: slow down; c: down", "120"))

    def test_retry_time_may_be_a_date_or_nonsense(self):
        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        self.assertEqual(retry_seconds("Tue, 22 Dec 2026 00:05:00 GMT", now), 300)
        self.assertIsNone(retry_seconds("soon", now))
        far = "Fri, 22 Dec 2090 00:00:00 GMT"
        self.assertEqual(combine([("a", Failure(4, "x", "60")), ("b", Failure(4, "y", far))])[2], far)
        self.assertEqual(combine([("a", Failure(4, "x", "soon")), ("b", Failure(4, "y", "60"))])[2], "60")
        self.assertEqual(combine([("a", Failure(4, "x", "soon"))])[2], "soon")

    def test_describe_keeps_a_retry_time_only_when_given(self):
        self.assertEqual(describe(Failure(5, "down")), {"code": 5, "error": "down"})
        self.assertEqual(describe(Failure(4, "wait", "9")), {"code": 4, "error": "wait", "retry_after": "9"})


if __name__ == "__main__":
    unittest.main()
