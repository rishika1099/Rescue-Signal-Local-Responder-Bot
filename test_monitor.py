import argparse
import io
import json
import unittest
from unittest.mock import MagicMock, patch

import requests

import monitor as m


def event(uid="1", text="Fire in Seattle, WA #RescueSignalSOS", **fields):
    return json.dumps(
        {
            "data": {"id": uid, "text": text, "lang": "en", **fields},
            "matching_rules": [{"id": "77"}],
        }
    ).encode()


def response(code=200, body=None, lines=()):
    r = MagicMock(status_code=code, headers={})
    r.__enter__.return_value = r
    r.json.return_value = body
    r.iter_lines.return_value = iter(lines)
    return r


class ShadowTests(unittest.TestCase):
    def test_all_authors_and_exact_tag(self):
        lines = [
            b"",
            b"bad",
            event("1", author_id="101"),
            event("1"),
            event("2", "fire #RescueSignalSOSNow"),
            event("3", "fire #rescuesignalsos", author_id="102"),
            event("4", "https://example.org/#RescueSignalSOS"),
            event("5", "fire #RescueSignalSOS", entities={"hashtags": []}),
            event("6", "truncated", note_tweet={"text": "fire #RescueSignalSOS"}),
            event("7").replace(b'"77"', b'"88"'),
        ]
        with patch("bot.classify_tweet", return_value="fire"), patch("monitor.log"):
            results = list(m.monitor(lines, None, "77"))
        self.assertEqual([r["source_id"] for r in results], ["1", "3", "6"])
        for r in results:
            self.assertFalse(r["sent"])
            self.assertEqual(r["mode"], "shadow")
            self.assertEqual(r["category"], "fire")
            self.assertFalse(set(r) & {"author_id", "reply", "report", "text"})
        self.assertNotIn("Fire in Seattle", json.dumps(results))

    def test_custom_tag_matches_rule_and_body(self):
        session = MagicMock()
        session.get.return_value = response(body={"meta": {"result_count": 0}})
        session.post.return_value = response(201, {"data": [{"id": "77"}]})
        m.find_rule(session, True, "RescueSignalPing")
        self.assertEqual(
            session.post.call_args.kwargs["json"]["add"][0]["value"],
            "#RescueSignalPing",
        )
        with self.assertRaises(argparse.ArgumentTypeError):
            m.find_rule(session, True, "#Help OR from:user")
        lines = [event(), event("2", "fire #rescuesignalping")]
        with patch("bot.classify_tweet", return_value="fire") as classify:
            results = list(m.monitor(lines, None, "77", tag="RescueSignalPing"))
        self.assertEqual([r["source_id"] for r in results], ["2"])
        classify.assert_called_once_with("fire", None)

    def test_sos_location_replay(self):
        lines = [
            event("1", "TEST ONLY. No emergency in Austin, TX. #RescueSignalSOS"),
            event("2", "TEST ONLY. No emergency in Austin. #RescueSignalSOS"),
            event("3", "TEST ONLY. No emergency in Austin, TX. #RescueSignal"),
        ]
        with patch("bot.classify_tweet") as classify:
            clear, ambiguous = m.monitor(lines, None)
        classify.assert_not_called()
        self.assertEqual(clear["location"], "Austin, TX")
        self.assertEqual(clear["reason"], "test_only")
        self.assertEqual(ambiguous["reason"], "ambiguous_city")
        self.assertIsNone(clear["tagged_draft"])
        self.assertIsNone(ambiguous["tagged_draft"])

    def test_manual_review(self):
        foreign = json.loads(event("3", geo={"place_id": "abc"}))
        foreign["includes"] = {"places": [{"id": "abc", "country_code": "CA"}]}
        lines = [
            event(lang="fr"),
            event("2", referenced_tweets=[{"type": "retweeted"}]),
            json.dumps(foreign),
            event("4", "#RescueSignalSOS"),
        ]
        with patch("bot.classify_tweet") as classify:
            results = list(m.monitor(lines, None))
        classify.assert_not_called()
        self.assertEqual(
            [r["reason"] for r in results],
            ["review_language", "review_repost", "outside_us", "empty_message"],
        )
        self.assertTrue(all(not r.get("tagged_draft") for r in results))

    def test_install_only_adds_missing_rule(self):
        session = MagicMock()
        session.get.return_value = response(
            body={"data": [{"id": "9", "value": "another"}]}
        )
        with self.assertRaises(m.MonitorError):
            m.find_rule(session)
        session.post.assert_not_called()
        session.post.return_value = response(201, {"data": [{"id": "77"}]})
        self.assertEqual(m.find_rule(session, install=True), "77")
        session.post.assert_called_once_with(
            m.RULES,
            json={"add": [{"value": "#RescueSignalSOS", "tag": "rescue-signal-shadow"}]},
            timeout=20,
            allow_redirects=False,
        )

    def test_paginated_rule_reuse(self):
        session = MagicMock()
        session.get.side_effect = [
            response(body={"meta": {"next_token": "next"}}),
            response(body={"data": [{"value": "#rescuesignalsos", "id": "77"}]}),
        ]
        self.assertEqual(m.find_rule(session, True), "77")
        self.assertEqual(
            session.get.call_args.kwargs["params"], {"pagination_token": "next"}
        )
        session.post.assert_not_called()

    @patch("monitor.log")
    @patch("monitor.time.sleep")
    def test_reconnect_and_deduplicate(self, sleep, log):
        session = MagicMock()
        limited = response(429)
        limited.headers["Retry-After"] = "90"
        session.get.side_effect = [
            response(lines=[event(lang="fr")]),
            requests.Timeout(),
            response(503),
            limited,
            response(lines=[event(lang="fr"), event("2", lang="fr")]),
            response(403),
        ]
        output = m.monitor(m.stream_lines(session), None, "77")
        self.assertEqual(next(output)["source_id"], "1")
        self.assertEqual(next(output)["source_id"], "2")
        with self.assertRaises(m.MonitorError):
            next(output)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [5, 10, 20, 90, 5])
        self.assertTrue(
            all(
                c.args == (m.STREAM,) and not c.kwargs["allow_redirects"]
                for c in session.get.call_args_list
            )
        )
        session.post.assert_not_called()

    def test_replay_never_connects(self):
        with patch("monitor.sys.argv", ["monitor.py", "replay"]), patch(
            "monitor.sys.stdin"
        ) as stdin, patch(
            "monitor.sys.stdout", new_callable=io.StringIO
        ) as output, patch(
            "monitor.load_model"
        ), patch(
            "monitor.requests.Session"
        ) as session:
            stdin.buffer = io.BytesIO(event(lang="es"))
            m.main()
            self.assertFalse(json.loads(output.getvalue())["sent"])
            session.assert_not_called()
