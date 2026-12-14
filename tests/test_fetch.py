"""Run:  python -m unittest discover tests     (no internet needed)"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import pdfs  # noqa: E402
from pipeline import quarters as Q  # noqa: E402
from pipeline.sources import india  # noqa: E402


def row(when, desc, text, name="x.pdf"):
    return {"an_dt": when, "desc": desc, "attchmntText": text, "attchmntFile": f"https://nsearchives.nseindia.in/corporate/{name}"}


def pages(*texts):
    return [{"page": i + 1, "text": t} for i, t in enumerate(texts)]


class Quarters(unittest.TestCase):
    def test_round_trip(self):
        for label, end in [("Q1FY27", date(2026, 6, 30)), ("Q2FY27", date(2026, 9, 30)),
                           ("Q3FY27", date(2026, 12, 31)), ("Q4FY26", date(2026, 3, 31))]:
            self.assertEqual(Q.period_end(label), end)
            self.assertEqual(Q.label(end), label)

    def test_call_date_to_quarter(self):
        self.assertEqual(Q.last_ended_before(date(2026, 11, 5)), "Q2FY27")
        self.assertEqual(Q.last_ended_before(date(2027, 1, 15)), "Q3FY27")
        self.assertEqual(Q.last_ended_before(date(2026, 12, 31)), "Q2FY27")

    def test_last_six(self):
        self.assertEqual(Q.last_n(6, date(2026, 12, 13)), ["Q2FY27", "Q1FY27", "Q4FY26", "Q3FY26", "Q2FY26", "Q1FY26"])


class Classify(unittest.TestCase):
    def test_earnings_deck_beats_later_roadshow_deck(self):
        rows = [row("18-Nov-2026 14:56:00", "Investor Presentation", "Investor Presentation", "late.pdf"),
                row("04-Nov-2026 22:03:00", "Investor Presentation", "Investor Presentation", "earnings.pdf"),
                row("04-Nov-2026 17:10:00", "Outcome of Board Meeting", "the financial results for the period ended September 30, 2026.")]
        found, _ = india.classify(rows, ["Q2FY27"])
        self.assertTrue(found["Q2FY27"]["presentation"]["url"].endswith("earnings.pdf"))

    def test_short_month_names(self):
        rows = [row("13-Aug-2026 17:44:00", "Outcome of Board Meeting", "the financial results for the period ended Jun 30, 2026.")]
        self.assertIsNotNone(india.classify(rows, ["Q1FY27"])[0]["Q1FY27"]["results"])

    def test_shareholder_letter_company(self):
        rows = [row("21-Oct-2026 15:22:00", "Outcome of Board Meeting", "Outcome of board meeting dated October 21, 2026.", "res.pdf"),
                row("21-Oct-2026 15:25:00", "General Updates", "copy of shareholders letter dated October 21, 2026.", "shl.pdf")]
        f = india.classify(rows, ["Q2FY27"])[0]["Q2FY27"]
        self.assertTrue(f["results"]["url"].endswith("res.pdf"))
        self.assertTrue(f["presentation"]["url"].endswith("shl.pdf"))

    def test_order_win_is_not_a_results_press_release(self):
        rows = [row("30-Oct-2026 17:02:00", "Outcome of Board Meeting", "the financial results for the period ended September 30, 2026."),
                row("31-Oct-2026 10:00:00", "Press Release", 'titled "BEL receives orders worth Rs. 1011 Crore".')]
        self.assertIsNone(india.classify(rows, ["Q2FY27"])[0]["Q2FY27"]["press_release"])

    def test_nothing_reported_yet(self):
        self.assertIsNone(india.classify([], ["Q3FY27"])[0]["Q3FY27"]["results"])


class Transcripts(unittest.TestCase):
    def test_cover_letter_is_rejected(self):
        self.assertFalse(pdfs.is_transcript(pages("Sub: Transcript of Conference Call. Available on our website."))[0])

    def test_call_date_is_not_the_letter_date(self):
        ps = pages("November 10, 2026. Transcript of the conference call organized on Thursday, 5th November 2026 at 16:00",
                   *["speech"] * 10)
        self.assertEqual(pdfs.call_date(ps, date(2026, 11, 10))[0], date(2026, 11, 5))

    def test_date_printed_on_every_page(self):
        self.assertEqual(pdfs.call_date(pages(*["Company May 11, 2026 speech"] * 8))[0], date(2026, 5, 11))

    def test_press_release_inside_results(self):
        self.assertEqual(pdfs.press_release_page(pages("Enclosed: press release", "", "accounts", "PRESS RELEASE\nResults")), 4)
        self.assertIsNone(pdfs.press_release_page(pages("Enclosed: press release", "accounts", "accounts")))

    def test_quarter_names(self):
        for text, want in [("Q2 FY27", "Q2FY27"), ("Q2 & H1 FY27", "Q2FY27"), ("Q4 FY '26", "Q4FY26"),
                           ("Q1 FY 2025-26", "Q1FY26"), ("Q3 FY2026", "Q3FY26"), ("no quarter", None)]:
            self.assertEqual(pdfs.quarter_mentioned(pages(text)), want, text)


if __name__ == "__main__":
    unittest.main()
