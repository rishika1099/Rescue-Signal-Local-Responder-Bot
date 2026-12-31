import unittest
from unittest.mock import patch
import bot
from disaster import MODEL, LABELS, load_model, standardize, classify_tweet


class RoutingTests(unittest.TestCase):
    def test_exact_latest(self):
        rows = [
            dict(id_str="101", text="help #rescuesignalsos"),
            dict(id=150, text="#RescueSignalSOS", lang="fr"),
            dict(id=140, text="#RescueSignalSOSNow"),
            dict(id=99, text="older #RescueSignalSOS"),
        ]
        for data in (rows, dict(data=rows), dict(statuses=list(reversed(rows)))):
            self.assertEqual(bot.get_recent_tweet(data, bot.HASHTAG)["id"], "101")

    def test_custom_and_missing(self):
        row = dict(
            tweet_id="5", full_text="Flood #relief", user=dict(screen_name="local")
        )
        self.assertIsNone(bot.get_recent_tweet([row], bot.HASHTAG))
        self.assertEqual(bot.get_recent_tweet(row, "Relief")["name"], "local")
        self.assertFalse(bot.draft(None, bot.HASHTAG, None)["sent"])
        self.assertEqual(
            bot.draft(dict(text=bot.HASHTAG), bot.HASHTAG, None)["status"],
            "empty_message",
        )

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            bot.get_recent_tweet([], "#one #two")
        with self.assertRaises(ValueError):
            bot.get_recent_tweet(dict(text="#RescueSignalSOS"), bot.HASHTAG)

    def test_reply_and_team(self):
        post = dict(id="21", name="local", text="Flash flood #RescueSignalSOS")
        with patch("bot.classify_tweet", return_value="flood") as classifier:
            out = bot.draft(post, bot.HASHTAG, None)
            classifier.assert_called_once_with("Flash flood", None)
        self.assertEqual(out["reply"]["in_reply_to_status_id"], "21")
        self.assertTrue(out["reply"]["text"].startswith("@local "))
        self.assertEqual(out["notification"]["suggested_team"], "water rescue")
        self.assertFalse(out["sent"])
        self.assertEqual(set(bot.DESKS), set(LABELS))

    def test_mixed_context(self):
        text = "Fire and flooding after a hurricane"
        self.assertEqual(standardize(text), text)


@unittest.skipUnless((MODEL / "config.json").exists(), "Train the local model first")
class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = load_model()

    def test_report(self):
        for text, label in [
            (
                "I can feel tremors, there are cracks in my wall. Please help",
                "earthquake",
            ),
            ("There is water all around, please help", "flood"),
        ]:
            with self.subTest(label=label):
                row = dict(id="10", text=text + " " + bot.HASHTAG)
                result = bot.draft(
                    bot.get_recent_tweet(row, bot.HASHTAG), bot.HASHTAG, self.assets
                )
                self.assertEqual(result["category"], label)
                self.assertFalse(result["sent"])

    def test_class_names(self):
        for label in LABELS:
            with self.subTest(label=label):
                self.assertEqual(classify_tweet(label, self.assets), label)
