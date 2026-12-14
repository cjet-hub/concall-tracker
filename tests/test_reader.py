import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import ledger, reader  # noqa: E402

GOOD = {
    "participants": {"management": ["A B"], "analysts": []}, "summary": [{"text": "x", "evidence": []}] * 5,
    "guidance": [{"key": "growth", "metric": "revenue_growth", "status": "raised"}],
    "guidance_dropped": [], "key_numbers": [], "new_promises": [],
    "promise_updates": [{"id": "T-Q1FY27-P1", "status": "on_track"}],
    "qa": {"themes": [], "dodged": []}, "tone": {"vs_last": "same"}, "red_flags": [], "not_discussed": []}
GUIDANCE, PROMISES = {"growth": {}}, {"T-Q1FY27-P1": {}}


def problems(**change):
    c = copy.deepcopy(GOOD)
    c.update(change)
    return " | ".join(reader.structure_problems(c, GUIDANCE, PROMISES))


class Structure(unittest.TestCase):
    def test_good(self):
        self.assertEqual(problems(), "")

    def test_forgotten_guidance_and_promise_are_reported(self):
        self.assertIn("neither", problems(guidance=[]))
        self.assertIn("0 updates", problems(promise_updates=[]))

    def test_replaced_needs_a_quote(self):
        self.assertIn("needs a quote", problems(guidance=[], guidance_dropped=[{"key": "growth", "status": "replaced"}]))

    def test_cannot_call_old_guidance_new(self):
        self.assertIn("cannot be `new`", problems(guidance=[{"key": "growth", "metric": "revenue_growth", "status": "new"}]))

    def test_words_not_parts_of_words(self):
        pages = [{"page": 1, "text": "We shall see. HAL placed an\norder; HAL's order."}]
        self.assertEqual(reader._mentions(["HAL", "an order"], pages), {"HAL": 2, "an order": 1})


class Ledger(unittest.TestCase):
    def call(self, quarter, guidance=(), new=(), updates=()):
        return {"quarter": quarter, "guidance": list(guidance), "new_promises": list(new), "promise_updates": list(updates),
                "previous_call": {"Q1FY27": None, "Q2FY27": "Q1FY27"}[quarter], "read_at": quarter}

    def test_guidance_lifecycle(self):
        first = self.call("Q1FY27", [{"key": k, "status": "new", "value": "1"} for k in ("a", "b", "c")])
        second = self.call("Q2FY27", [{"key": "a", "status": "quietly_dropped"}, {"key": "b", "status": "not_repeated"},
                                      {"key": "c", "status": "raised", "value": "2"}])
        g, _ = ledger.build([first, second])
        self.assertEqual({k: v["value"] for k, v in g.items()}, {"b": "1", "c": "2"})

    def test_updates_made_against_an_older_reading_are_ignored(self):
        first = self.call("Q1FY27", new=[{"id": "P", "text": "x"}])
        second = {**self.call("Q2FY27", updates=[{"id": "P", "status": "delivered"}]), "compared_with": {"Q1FY27": "an older reading"}}
        self.assertEqual(ledger.build([first, second])[1]["P"]["status"], "open")

    def test_silence_after_due_date_is_overdue_not_missed(self):
        first = self.call("Q1FY27", new=[{"id": "P", "text": "x", "due_quarter": "Q2FY27"}])
        second = self.call("Q2FY27", updates=[{"id": "P", "status": "not_mentioned"}])
        p = ledger.build([first, second])[1]["P"]
        self.assertEqual((p["status"], p["overdue"]), ("not_mentioned", True))


if __name__ == "__main__":
    unittest.main()
