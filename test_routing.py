import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import geonamescache

from bot import HASHTAG, draft, get_recent_tweet
from routing import route, directory, location, coverage_table, account_available


class LocalAgencyTests(unittest.TestCase):
    def setUp(self):
        self.as_of = date(2026, 12, 31)
        clock = patch("routing.utc_today", return_value=self.as_of)
        self.today = clock.start()
        self.addCleanup(clock.stop)

    def test_every_listed_service(self):
        terms = {"fire": "fire", "medical": "medical", "emergency": "flood"}
        for (city, state, service), entry in directory().items():
            with self.subTest(city=city, state=state, service=service):
                label = terms[service]
                msg = f"{label} in {city}, {state}"
                result = route(msg, label)
                self.assertEqual(result["location"], f"{city}, {state}")
                if not account_available(entry, self.as_of):
                    self.assertEqual(result["reason"], "review_account")
                    self.assertIsNone(result["tagged_draft"])
                    self.assertIsNone(result["handle"])
                    continue
                self.assertEqual(result["post_url"], entry["post_url"])
                self.assertEqual(result["handle"], entry["handle"])
                self.assertTrue(
                    result["tagged_draft"].startswith(entry["handle"] + " ")
                )
                self.assertTrue(result["source"].startswith("https://"))

    def test_published_coverage(self):
        states = {state for _, state, _ in directory()}
        self.assertEqual(states, set(geonamescache.GeonamesCache().get_us_states()))
        self.assertIn(
            coverage_table(), Path(__file__).with_name("README.md").read_text()
        )

    def test_local_jurisdictions(self):
        for place, label, handle in [
            ("Charleston, SC", "fire", "@charleston_fire"),
            ("Orange County, CA", "fire", "@OCFireAuthority"),
            ("Orange County, FL", "fire", "@OCFireRescue"),
            ("Virginia Beach, VA", "medical", "@VBRescueEMS"),
            ("Virginia Beach, VA", "fire", "@VirginiaBeachFD"),
            ("St. Paul, MN", "fire", "@stpaulfiredept"),
            ("St Louis, MO", "flood", "@CityEMA"),
            ("San José, CA", "fire", "@SJFD"),
            ("Portland, OR", "fire", "@pdxfire"),
            ("Harris County, Texas", "flood", "@ReadyHarris"),
            ("Fairfax County, Virginia", "fire", "@ffxfirerescue"),
        ]:
            with self.subTest(place=place):
                result = route(f"{label} in {place}", label)
                self.assertEqual(result["handle"], handle)
                self.assertTrue(result["source_checked"])
        self.assertEqual(
            route("fire in Maui County, HI", "fire")["reason"], "no_verified_route"
        )

    def test_accounts_without_current_evidence(self):
        for place, label in [
            ("Charleston, WV", "fire"),
            ("Polk County, IA", "flood"),
            ("Maui County, HI", "flood"),
            ("Dallas, TX", "fire"),
        ]:
            result = route(f"{label} in {place}", label)
            self.assertEqual(result["reason"], "review_account")
            self.assertIsNone(result["tagged_draft"])
            self.assertIsNone(result["handle"])

    def test_cached_entry_expires(self):
        entry = directory()["Seattle", "WA", "fire"]
        self.today.return_value = date.fromisoformat(entry["post_date"]) + timedelta(
            days=90
        )
        self.assertEqual(route("fire in Seattle, WA", "fire")["handle"], "@SeattleFire")
        self.today.return_value += timedelta(days=1)
        self.assertEqual(
            route("fire in Seattle, WA", "fire")["reason"], "review_account"
        )
        self.assertFalse(
            account_available(dict(entry, review="affiliation_unclear"), self.as_of)
        )

    def test_weather_and_fire_language_is_not_a_place(self):
        for text in [
            "Strong winds",
            "Rehab in progress",
            "A brush fire",
            "Christmas storm",
            "Storm 65 mi NNE of Huntsville AL",
            "Smoke in Midtown Manhattan",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(location(text)[0])
        self.assertEqual(location("Fire in Brush, CO")[0], ("Brush", "CO"))

    def test_compact_locations(self):
        for text in [
            "Fire #SanFrancisco",
            "Fire across San Francisco",
            "Fire 📍 San Francisco's waterfront",
        ]:
            self.assertEqual(location(text)[0], ("San Francisco", "CA"))
        for text in [
            "Fire near #SanFrancisco",
            "Fire #SanFrancisco and #Seattle",
            "Fire #NYCwx",
            "Fire #SanFrancisco, TX",
        ]:
            self.assertIsNone(location(text)[0])

    def test_heat_and_medical_review(self):
        from disaster import classify_tweet, incident_cues

        for cue in [
            "heat wave",
            "ExtremeHeat",
            "heat advisory",
            "excessive heat",
            "cooling centers will be open",
        ]:
            text = cue + " in NYC"
            self.assertEqual(classify_tweet(text, None), "extreme heat")
            self.assertEqual(route(text, "extreme heat")["handle"], "@nycemergencymgt")
        self.assertFalse(incident_cues("Miami Heat game"))
        self.assertEqual(
            classify_tweet("Heat stroke during a heat wave", None), "medical"
        )
        for text in ["No extreme heat in NYC", "Fire during heat wave in NYC"]:
            self.assertEqual(route(text, "extreme heat")["reason"], "review_incident")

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
            "fire in Portland, ME",
            "fire in Charleston",
            "fire near Portland, OR",
            "fire in Fairfax, VA",
            "fire in Fairfax County",
            "fire in Arlington County, TX",
            "fire in Miami, FL",
            "fire in Miami-Dade County, FL and Orlando, FL",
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
            "text": "@Someone Need an ambulance, diabetes at 123 Main St in Austin, TX #RescueSignalSOS",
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
