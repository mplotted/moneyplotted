"""Fast checks for the pure logic (no network, no API keys): python -m unittest discover -s tests"""
import os
import tempfile
import unittest

# Always a throwaway data dir: tests must never write into a real database, even if YTAUTO_DATA_DIR is set.
os.environ["YTAUTO_DATA_DIR"] = tempfile.mkdtemp(prefix="ytauto-test-")

from ytauto import db  # noqa: E402
from ytauto.production import data, subtitles, tts  # noqa: E402

db.init()


class Calculators(unittest.TestCase):
    def test_compound_matches_episode_1(self):
        self.assertAlmostEqual(data.fv_monthly(200, 0.07, 40), 494308, delta=5)

    def test_monthly_needed_for_a_million(self):
        self.assertAlmostEqual(data.monthly_needed(1_000_000, 0.07, 40), 405, delta=1)

    def test_rule_of_72(self):
        self.assertAlmostEqual(data.rule_of_72(7), 10.29, places=2)

    def test_loan_payment(self):
        self.assertAlmostEqual(data.loan_payment(300_000, 0.06, 30), 1798.65, delta=0.5)


class Speech(unittest.TestCase):
    def test_money_and_percent(self):
        out = tts.normalize_for_speech("Invest $200 a month at 7% for 40 years.")
        self.assertIn("two hundred dollars a month", out)
        self.assertIn("seven percent", out)

    def test_scaled_money(self):
        self.assertIn("one point six million dollars", tts.normalize_for_speech("about $1.6 million"))

    def test_sentence_split(self):
        self.assertEqual(len(tts.split_sentences("One. Two? Three!")), 3)


class Subtitles(unittest.TestCase):
    def test_chapters_start_at_zero(self):
        ch = subtitles.chapters([(0, "Intro"), (30, "Middle"), (75, "End")])
        self.assertEqual(ch[0][0], "0:00")
        self.assertGreaterEqual(len(ch), 3)

    def test_srt_format(self):
        srt = subtitles.build_srt([(0.0, 2.5, "Hello there."), (2.5, 5.0, "General Kenobi.")])
        self.assertIn("00:00:00,000 --> ", srt)


class Ideas(unittest.TestCase):
    def test_fingerprint_ignores_order_and_filler(self):
        from ytauto.research import ideas
        self.assertEqual(ideas.fingerprint("Rent vs Buy: The Math"), ideas.fingerprint("The math of buy vs rent"))

    def test_duplicate_rejected(self):
        from ytauto.research import ideas
        self.assertIsNotNone(ideas.add({"title": "Why Starter Homes Disappeared, Plotted", "pillar": "priced_out"}))
        self.assertIsNone(ideas.add({"title": "Why starter homes disappeared", "pillar": "priced_out"}))


class Calendar(unittest.TestCase):
    def test_week_has_long_and_short_slots(self):
        from ytauto import pipeline
        kinds = [k for _, k in pipeline.upcoming_slots(7)]
        self.assertGreaterEqual(kinds.count("long"), 2)
        self.assertGreaterEqual(kinds.count("short"), 6)


if __name__ == "__main__":
    unittest.main()
