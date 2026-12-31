import unittest
from unittest.mock import patch

from bot import HASHTAG, draft, get_recent_tweet
from routing import route, directory, location


class LocalAgencyTests(unittest.TestCase):
    def test_every_listed_service(self):
        terms = {"fire": "fire", "medical": "medical", "emergency": "flood"}
        for (city, state, service), entry in directory().items():
            with self.subTest(city=city, state=state, service=service):
                label = terms[service]
                msg = f"{label} in {city}, {state}"
                result = route(msg, label)
                self.assertEqual(result["handle"], entry["handle"])
                self.assertTrue(
                    result["tagged_draft"].startswith(entry["handle"] + " ")
                )
                self.assertTrue(result["source"].startswith("https://"))

    def test_category_changes_recipient(self):
        for word, label, account in [
            ("ambulance", "medical", "@ATCEMS"),
            ("explosion", "explosion", "@austinfiredept"),
            ("flood", "flood", "@AustinHSEM"),
        ]:
            self.assertEqual(
                route(f"{word} in Austin, Texas", label)["handle"], account
            )

    def test_no_unsafe_fallback(self):
        for text in [
            "fire",
            "fire in Portland, OR",
            "fire in Austin",
            "fire in Houston, MO",
            "fire in Chicago, TX",
            "fire in Houston, TX and Austin, TX",
            "fire outside Los Angeles, CA",
            "fire in Los Angeles County",
            "fire in Seattle, Canada",
            "fire on Chicago Avenue",
            "fire @Seattle",
            "fire https://example.org/NYC",
            "fire near NYC",
            "no fire in Seattle",
            "fire drill in Chicago",
            "fire and flood in Chicago",
            "news in Seattle",
            "fire in East Chicago, IN",
            "fire in West New York, NJ",
        ]:
            with self.subTest(text=text):
                result = route(text, "fire")
                self.assertIsNone(result["handle"])
                self.assertIsNone(result["tagged_draft"])
        self.assertIsNone(route("pollution in Seattle, WA", "pollution")["handle"])
        self.assertIsNone(route("medical in Denver, CO", "medical")["handle"])

    def test_borough_aliases(self):
        for place in [
            "NYC",
            "New York City",
            "New York, NY",
            "Brooklyn, NY",
            "Manhattan, New York",
        ]:
            self.assertEqual(route("Fire in " + place, "fire")["handle"], "@FDNY")
        self.assertEqual(location("Fire in Washington, D.C.")[0], ("Washington", "DC"))
        self.assertIsNone(route("Fire in Brooklyn", "fire")["handle"])

    def test_private_content_stays_out_of_tag(self):
        row = {
            "id_str": "90",
            "text": "@Someone Need an ambulance, diabetes at 123 Main St in Austin, TX #RescueSignal",
            "username": "resident",
        }
        with patch("bot.classify_tweet", return_value="medical"):
            out = draft(get_recent_tweet([row], HASHTAG), HASHTAG, None)
        self.assertFalse(out["sent"])
        self.assertEqual(out["status"], "pending_review")
        self.assertNotIn("@ATCEMS", out["reply"]["text"])
        self.assertEqual(
            out["notification"]["tagged_draft"],
            "@ATCEMS Unverified medical report in Austin, TX. For situational awareness only.",
        )
