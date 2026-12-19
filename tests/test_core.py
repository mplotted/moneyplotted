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


class FactCheck(unittest.TestCase):
    """The stored fact-check must describe the script that is rendered, not the one before a repair."""

    def _script(self, text):
        return {"kind": "long", "scenes": [{"narration": text}], "claims": [], "sources": []}

    def test_repaired_script_is_checked_again(self):
        from unittest import mock
        from ytauto.production import script as S
        wrong = {"items": [{"claim": "x", "status": "wrong", "correction": "y", "evidence_url": "u"}]}
        ok = {"items": [{"claim": "y", "status": "verified", "correction": "", "evidence_url": "u"}]}
        with mock.patch.object(S.llm, "generate_json", side_effect=[wrong, ok]) as gen, \
                mock.patch.object(S, "repair", side_effect=lambda sc, p, k, v: self._script("fixed")):
            out = S.fact_check(self._script("orig"), "t1")
        self.assertEqual(gen.call_count, 2)
        self.assertEqual(out["_factcheck"], ok)
        self.assertEqual(out["_factcheck_history"], [wrong])
        self.assertEqual(out["scenes"][0]["narration"], "fixed")

    def test_only_one_repair_round(self):
        from unittest import mock
        from ytauto.production import script as S
        wrong = {"items": [{"claim": "x", "status": "wrong", "correction": "y", "evidence_url": "u"}]}
        with mock.patch.object(S.llm, "generate_json", side_effect=[wrong, wrong]) as gen, \
                mock.patch.object(S, "repair", side_effect=lambda sc, p, k, v: self._script("fixed")) as rep:
            out = S.fact_check(self._script("orig"), "t2")
        self.assertEqual(gen.call_count, 2)
        self.assertEqual(rep.call_count, 1)
        self.assertEqual(out["_factcheck"], wrong)   # still wrong: QC will block it

    def test_pause_keeps_found_problems_for_the_resume(self):
        from unittest import mock
        from ytauto import costs
        from ytauto.production import script as S
        wrong = {"items": [{"claim": "x", "status": "wrong", "correction": "y", "evidence_url": "u"}]}
        ok = {"items": [{"claim": "y", "status": "verified", "correction": "", "evidence_url": "u"}]}
        saved = []
        with mock.patch.object(S.llm, "generate_json", side_effect=[wrong]), \
                mock.patch.object(S, "repair", side_effect=costs.BudgetExceeded("paused")):
            with self.assertRaises(costs.BudgetExceeded):
                S.fact_check(self._script("orig"), "t3", save=saved.append)
        disk = saved[-1]
        self.assertTrue(disk["_pending_problems"][0].startswith("FACT ERROR: 'x'"))
        # resume: the saved problems are repaired first, then checked once; no fresh first check
        with mock.patch.object(S.llm, "generate_json", side_effect=[ok]) as gen, \
                mock.patch.object(S, "repair", side_effect=lambda sc, p, k, v: self._script("fixed")) as rep:
            out = S.fact_check(dict(disk), "t3")
        self.assertEqual(rep.call_args[0][1], disk["_pending_problems"])
        self.assertEqual(gen.call_count, 1)
        self.assertEqual(out["scenes"][0]["narration"], "fixed")
        self.assertNotIn("_pending_problems", out)


class BudgetPause(unittest.TestCase):
    """A budget pause keeps the paid repair and does not use up a try."""

    def test_repaired_script_survives_a_budget_pause(self):
        import json
        from pathlib import Path
        from unittest import mock
        from ytauto import costs, pipeline
        from ytauto.production import script as S
        vid = "2099-01-01-long-budget-pause-test"
        d = Path(tempfile.mkdtemp())
        db.ex("INSERT INTO videos(id,kind,status,slot_at,dir,attempts,title,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
              (vid, "long", "qc_failed", "2099-01-01T20:00:00+00:00", str(d), 1, "t", db.now(), db.now()))
        db.update_video(vid, qc={"errors": ["1 claim(s) flagged wrong by fact-check"]})
        wrong = {"items": [{"claim": "x", "status": "wrong", "correction": "y", "evidence_url": "u"}]}
        (d / "script.json").write_text(json.dumps({"kind": "long", "scenes": [{"narration": "orig"}], "_factcheck": wrong}))
        fixed = {"kind": "long", "scenes": [{"narration": "fixed"}]}
        with mock.patch.object(S, "repair", return_value=dict(fixed)) as rep, \
                mock.patch.object(S.llm, "generate_json", side_effect=costs.BudgetExceeded("limit")):
            self.assertEqual(pipeline.produce_one(vid), "budget")
        self.assertEqual(rep.call_count, 1)
        self.assertEqual(db.get_video(vid)["attempts"], 1)
        saved = json.loads((d / "script.json").read_text())
        self.assertTrue(saved["_pending_factcheck"])
        self.assertEqual(saved["scenes"][0]["narration"], "fixed")
        # next run: no second repair, only the check
        ok = {"items": [{"claim": "y", "status": "verified", "correction": "", "evidence_url": "u"}]}
        with mock.patch.object(S, "repair") as rep2, \
                mock.patch.object(S.llm, "generate_json", return_value=ok), \
                mock.patch.object(pipeline, "stage_render", side_effect=costs.BudgetExceeded("stop here")):
            self.assertEqual(pipeline.produce_one(vid), "budget")
        self.assertEqual(rep2.call_count, 0)
        saved = json.loads((d / "script.json").read_text())
        self.assertNotIn("_pending_factcheck", saved)
        self.assertEqual(saved["_factcheck"], ok)


class Retention(unittest.TestCase):
    def test_public_data_older_than_30_days_is_deleted(self):
        from ytauto.research import competitors
        db.ex("INSERT OR REPLACE INTO competitor_videos(video_id,channel_id,fetched_at) VALUES('old','c','2020-01-01T00:00:00+00:00')")
        db.ex("INSERT OR REPLACE INTO competitor_videos(video_id,channel_id,fetched_at) VALUES('new','c',?)", (db.now(),))
        competitors.purge_stale(30)
        ids = {r["video_id"] for r in db.q("SELECT video_id FROM competitor_videos")}
        self.assertNotIn("old", ids)
        self.assertIn("new", ids)


if __name__ == "__main__":
    unittest.main()


class StuckSchedule(unittest.TestCase):
    """A scheduled video still private an hour after its slot is logged once, with YouTube's reason."""

    def test_stuck_video_logged_once(self):
        from unittest import mock
        from ytauto.publishing import youtube as Y
        vid = "2000-01-01-long-stuck-test"
        db.ex("INSERT INTO videos(id,kind,status,slot_at,dir,attempts,title,youtube_id,created_at,updated_at) "
              "VALUES(?,?,?,?,?,?,?,?,?,?)",
              (vid, "long", "scheduled", "2000-01-01T20:00:00+00:00", "/tmp", 1, "t", "abc123", db.now(), db.now()))
        item = {"id": "abc123", "status": {"privacyStatus": "private", "uploadStatus": "processed",
                                           "publishAt": "2000-01-01T20:00:00Z"}, "snippet": {}}
        with mock.patch.object(Y, "service"), mock.patch.object(Y, "_execute", return_value={"items": [item]}):
            self.assertEqual(Y.sync_status(), 0)
            Y.sync_status()
        logs = db.q("SELECT message FROM events WHERE message LIKE ?", (f"%{vid}%herkese açık değil%",))
        self.assertEqual(len(logs), 1)
        self.assertIn("privacyStatus=private", logs[0]["message"])
        self.assertEqual(db.get_video(vid)["status"], "scheduled")
        with mock.patch.object(Y, "service"), mock.patch.object(Y, "_execute", return_value={"items": []}):
            Y.sync_status()
        self.assertIn("bulunamadı", db.get_video(vid)["meta"]["stuck_status"])
