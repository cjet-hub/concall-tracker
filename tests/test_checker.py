import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import checker  # noqa: E402

PAGES = [
    {"page": 1, "text": "MANAGEMENT: MR. NIKHIL RAO\n"},
    {"page": 2, "text": "Nikhil Rao: \nWe expect revenue growth of 25%-30% in the\nBTS business year-\non-year. Our order book stood at INR2,000 crores.\n"
                        "Vayun Jain: \nSo you are guiding for 40% growth next year, is that right?\n"},
    {"page": 3, "text": "Nikhil Rao: \nIt’s too early to say. We will commission the new inter-\nnational facility by March.\n"},
]
MGMT = ["Nikhil Rao"]


def ev(quote, page=2):
    return {"quote": quote, "page": page}


def call(**kw):
    base = {"participants": {"management": MGMT}, "qa": {"themes": [], "dodged": []}}
    base.update(kw)
    return base


class Quotes(unittest.TestCase):
    def setUp(self):
        self.t = checker.Transcript(PAGES)

    def ok(self, quote, page=2, management=None):
        return checker.check_quote(ev(quote, page), self.t, management)

    def test_line_breaks_and_quote_styles_are_ignored(self):
        self.assertTrue(self.ok("revenue growth of 25%–30% in the BTS business year-on-year")["verified"])
        self.assertTrue(self.ok("It's too early to say.", 3)["verified"])
        self.assertTrue(self.ok("commission the new international facility", 3)["verified"])

    def test_one_changed_word_fails(self):
        self.assertFalse(self.ok("We expect revenue growth of 25%-35% in the BTS business")["verified"])
        self.assertFalse(self.ok("We expect sales growth of 25%-30% in the BTS business")["verified"])

    def test_stitched_quote_fails(self):
        self.assertFalse(self.ok("We expect revenue growth ... Our order book stood at INR2,000 crores")["verified"])

    def test_wrong_page_is_corrected(self):
        e = self.ok("It's too early to say.", 2)
        self.assertTrue(e["verified"])
        self.assertEqual(e["page"], 3)

    def test_short_quote_fails(self):
        self.assertFalse(self.ok("25%-30%")["verified"])

    def test_analyst_words_are_not_guidance(self):
        e = self.ok("guiding for 40% growth next year", 2, MGMT)
        self.assertFalse(e["verified"])
        self.assertIn("Vayun Jain", e["check_note"])


class Headings(unittest.TestCase):
    PAGES = [{"page": 1, "text": "Atul Lall: \nGood evening.\nLighting: \nOur lighting revenue was INR200 crores this quarter.\n"
                                 "Moderator: \nWe will take the first question.\nSomeone Unlisted: \nWill you do 400 crores of lighting revenue next year?\n"}]

    def says(self, quote):
        t = checker.Transcript(self.PAGES, ["Atul Lall"])
        return checker.check_quote(ev(quote, 1), t, ["Atul Lall"])

    def test_section_heading_is_not_a_speaker(self):
        e = self.says("Our lighting revenue was INR200 crores this quarter.")
        self.assertTrue(e["verified"], e["check_note"])
        self.assertEqual(e["speaker"], "Atul Lall")

    def test_unlisted_analyst_in_the_qa_is_still_caught(self):
        self.assertFalse(self.says("Will you do 400 crores of lighting revenue next year?")["verified"])


class Items(unittest.TestCase):
    def test_value_must_be_in_the_quote(self):
        good = {"label": "BTS growth", "value": "25-30%", "evidence": [ev("revenue growth of 25%-30%")]}
        bad = {"label": "BTS growth", "value": "28%", "evidence": [ev("revenue growth of 25%-30%")]}
        report = checker.check(call(guidance=[good, bad]), PAGES)
        self.assertTrue(good["verified"])
        self.assertFalse(bad["verified"])
        self.assertEqual((report["items"], report["items_verified"], report["quotes_verified"]), (2, 1, 2))

    def test_invented_figure_in_summary(self):
        s = {"text": "Order book is INR 2,400 crores", "evidence": [ev("Our order book stood at INR2,000 crores.")]}
        checker.check(call(summary=[s]), PAGES)
        self.assertIn("2400", s["check_note"])

    def test_figure_from_an_earlier_call_is_allowed(self):
        s = {"text": "Order book up from 1,800 to 2,000 crores", "evidence": [ev("Our order book stood at INR2,000 crores.")]}
        checker.check(call(summary=[s]), PAGES, earlier={"value": "INR1,800 crores"})
        self.assertTrue(s["verified"], s["check_note"])

    def test_missing_quote_fails_except_not_mentioned(self):
        flag = {"text": "Auditor resigned", "evidence": []}
        silent = {"id": "X", "status": "not_mentioned", "evidence": []}
        checker.check(call(red_flags=[flag], promise_updates=[silent]), PAGES)
        self.assertFalse(flag["verified"])
        self.assertTrue(silent["verified"])

    def test_numbers(self):
        self.assertEqual(checker.numbers("INR2,000 crores in Q2 FY27, 12.50% and twenty"), {"2000", "12.5", "20"})


if __name__ == "__main__":
    unittest.main()
