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
            json={
                "add": [{"value": "#RescueSignalSOS", "tag": "rescue-signal-shadow"}]
            },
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


class LiveSelfTest(unittest.TestCase):
    scenario = "TEST ONLY. No emergency. Simulated fire in Austin, TX. @tester #RescueSignalSOS"

    def setUp(self):
        from datetime import date

        self.user = MagicMock()
        self.user.get.return_value = response(
            body={"data": {"id": "123", "username": "Tester"}}
        )
        self.user.post.return_value = response(201, {"data": {"id": "789"}})
        self.stdout = self.enterContext(
            patch("monitor.sys.stdout", new_callable=io.StringIO)
        )
        self.enterContext(patch("monitor.log"))
        self.enterContext(patch("routing.utc_today", return_value=date(2026, 12, 31)))
        self.classify = self.enterContext(
            patch("bot.classify_tweet", return_value="fire")
        )
        self.valid = event("45", self.scenario, author_id="123", username="Tester")

    def run_live(self, *lines):
        m.live_test(lines, None, "77", m.HASHTAG, self.user)

    def test_private_preview_and_single_public_self_reply(self):
        self.run_live(self.valid, self.valid)
        preview, posted = map(json.loads, self.stdout.getvalue().splitlines())
        self.assertEqual(preview["agency"], "Austin Fire Department")
        self.assertEqual(preview["would_tag"], "@austinfiredept")
        self.assertFalse(preview["sent"])
        self.assertTrue(posted["sent"])
        self.assertEqual(posted["reply_id"], "789")
        self.user.post.assert_called_once_with(
            "https://api.x.com/2/tweets",
            json={
                "text": "@Tester Rescue Signal self-test complete. No emergency. No responders contacted.",
                "reply": {"in_reply_to_tweet_id": "45"},
            },
            timeout=20,
            allow_redirects=False,
        )

    def test_replay_preview_is_local(self):
        (preview,) = m.monitor([self.valid], None)
        self.assertFalse(preview["sent"])
        self.assertEqual(preview["would_tag"], "@austinfiredept")
        self.assertNotIn("tagged_draft", preview)

    def test_ignore_unrelated_or_unsafe_inputs(self):
        self.run_live(
            event(text=self.scenario, author_id="456"),
            event(text=self.scenario),
            event(text=self.scenario.replace("@tester", "@another"), author_id="123"),
            event(text=self.scenario + " @another", author_id="123"),
            event(
                text=self.scenario,
                author_id="123",
                referenced_tweets=[{"type": "replied_to"}],
            ),
            event(text=self.scenario, author_id="123", lang="fr"),
            event(text="fire in Austin, TX @Tester #RescueSignalSOS", author_id="123"),
        )
        self.user.post.assert_not_called()
        self.classify.assert_not_called()

    def test_no_eligible_team(self):
        self.run_live(
            event(text=self.scenario.replace("Austin, TX", "Austin"), author_id="123")
        )
        self.assertEqual(json.loads(self.stdout.getvalue())["reason"], "ambiguous_city")
        self.user.post.assert_not_called()

    def test_never_post_as_agency(self):
        self.user.get.return_value = response(
            body={"data": {"id": "123", "username": "AustinFireDept"}}
        )
        with self.assertRaises(m.MonitorError):
            self.run_live(self.valid)
        self.user.post.assert_not_called()

    def test_no_retry_after_uncertain_delivery(self):
        self.user.post.side_effect = requests.Timeout()
        with self.assertRaisesRegex(m.MonitorError, "delivery unknown"):
            self.run_live(self.valid, self.valid)
        self.user.post.assert_called_once()
        self.assertFalse(json.loads(self.stdout.getvalue())["sent"])

    def test_reject_app_token_for_user(self):
        with patch("monitor.sys.argv", ["monitor.py", "live-test"]), patch.dict(
            "os.environ", {"X_BEARER_TOKEN": "mock", "X_USER_ACCESS_TOKEN": "mock"}
        ), patch("monitor.requests.Session") as session, patch(
            "monitor.sys.stderr"
        ), self.assertRaises(
            SystemExit
        ):
            m.main()
        session.assert_not_called()

    def test_cli_separates_read_and_write_tokens(self):
        app = MagicMock()
        app.get.side_effect = [
            response(body={"data": [{"value": m.HASHTAG, "id": "77"}]}),
            response(lines=[self.valid]),
        ]
        app.__enter__.return_value = app
        self.user.__enter__.return_value = self.user
        app.headers = {}
        self.user.headers = {}
        with patch("monitor.sys.argv", ["monitor.py", "live-test"]), patch.dict(
            "os.environ",
            {"X_BEARER_TOKEN": "mockapp", "X_USER_ACCESS_TOKEN": "mockuser"},
        ), patch("monitor.requests.Session", side_effect=[app, self.user]), patch(
            "monitor.load_model", return_value=None
        ):
            m.main()
        self.assertEqual(app.headers["Authorization"], "Bearer mockapp")
        self.assertEqual(self.user.headers["Authorization"], "Bearer mockuser")
        self.assertIn("author_id", app.get.call_args.kwargs["params"]["tweet.fields"])
        app.post.assert_not_called()
        self.user.get.assert_called_once_with(
            "https://api.x.com/2/users/me", timeout=20, allow_redirects=False
        )
        self.user.post.assert_called_once()
        self.assertNotIn("mockuser", self.stdout.getvalue())


class LoginTests(unittest.TestCase):
    @patch.dict("os.environ", {"X_CLIENT_ID": "mock-client"})
    @patch("x_login.requests.post")
    @patch("x_login.receive_code", return_value="mock-code")
    def test_login_modes(self, callback, post):
        import x_login
        from urllib.parse import urlsplit, parse_qs
        import base64, hashlib

        post.return_value = response(body={"access_token": "mock-token"})
        for private in (False, True):
            with patch("x_login.sys.stdin.isatty", return_value=True), patch(
                "x_login.getpass", return_value="fake-secret"
            ):
                self.assertEqual(
                    x_login.login(write=private, confidential=private), "mock-token"
                )
            url, state = callback.call_args.args
            query = parse_qs(urlsplit(url).query)
            self.assertEqual(query["state"], [state])
            self.assertEqual(query["redirect_uri"], ["http://127.0.0.1:8080/callback"])
            self.assertEqual("tweet.write" in query["scope"][0].split(), private)
            self.assertNotIn("fake-secret", url)
            kwargs = post.call_args.kwargs
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(
                kwargs["auth"], ("mock-client", "fake-secret") if private else None
            )
            self.assertEqual("client_id" in kwargs["data"], not private)
            verifier = kwargs["data"]["code_verifier"]
            expected = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
            )
            self.assertEqual(query["code_challenge"], [expected])

    def test_callback_ignores_wrong_state(self):
        import x_login

        fake = MagicMock()
        fake.__enter__.return_value = fake
        with patch("x_login.HTTPServer", return_value=fake) as server, patch(
            "x_login.webbrowser.open", return_value=True
        ):

            def send():
                handler = MagicMock()
                handler.headers = {"Host": "127.0.0.1:8080"}
                handler.server = fake
                handler.path = "/callback?state=other&code=bad"
                server.call_args.args[1].do_GET(handler)
                handler.send_error.assert_called_once_with(400)
                self.assertIsNone(fake.code)
                handler.path = "/callback?state=expected&code=good"
                server.call_args.args[1].do_GET(handler)

            fake.handle_request.side_effect = send
            self.assertEqual(x_login.receive_code("mock", "expected"), "good")
            self.assertEqual(server.call_args.args[0], ("127.0.0.1", 8080))

    def test_auth_check_never_opens_stream_or_posts(self):
        with patch(
            "monitor.sys.argv", ["monitor.py", "auth-check", "--confidential"]
        ), patch("monitor.login", return_value="fake-token") as login, patch(
            "monitor.requests.Session"
        ) as session, patch(
            "monitor.sys.stdout", new_callable=io.StringIO
        ) as stdout:
            user = session.return_value.__enter__.return_value
            user.get.return_value = response(
                body={"data": {"id": "123", "username": "tester"}}
            )
            m.main()
            login.assert_called_once_with(confidential=True)
            user.get.assert_called_once_with(
                "https://api.x.com/2/users/me", timeout=20, allow_redirects=False
            )
            user.post.assert_not_called()
            self.assertNotIn("fake-token", stdout.getvalue())


class URLPreviewTests(unittest.TestCase):
    url = "https://mobile.twitter.com/person/status/123/photo/1?s=20#tracking"

    def setUp(self):
        from datetime import date

        self.enterContext(patch("routing.utc_today", return_value=date(2026, 12, 31)))
        self.client = self.enterContext(
            patch("tweet_url.requests.Session")
        ).return_value.__enter__.return_value

    def embed(self, text, lang="en"):
        self.client.get.return_value = response(
            body={
                "url": "https://twitter.com/person/status/123",
                "html": f'<blockquote class="twitter-tweet"><p lang="{lang}">{text}</p>Chicago, IL</blockquote><script>flood</script>',
            }
        )

    @patch("monitor.load_model", return_value=None)
    def test_author_and_mentions(self, model):
        for profile, mention, reason in [
            ("NYCEmergencyMgt", "", "original_author"),
            ("someone", "@NYCEmergencyMgt.", "already_mentioned"),
            ("someone", "@NYCEmergencyMgtX", "review_tag"),
        ]:
            with self.subTest(reason=reason):
                self.embed("Excessive heat in NYC " + mention)
                self.client.get.return_value.json.return_value["author_url"] = (
                    "https://x.com/" + profile
                )
                result = m.url_preview(self.url)
                self.assertEqual(result["reason"], reason)
                self.assertEqual(bool(result["would_tag"]), reason == "review_tag")
                self.assertFalse(result["sent"])
                self.client.post.assert_not_called()

    def test_shadow_author_expansion(self):
        row = json.loads(
            event("4", "Heat advisory for NYC #RescueSignalSOS", author_id="123")
        )
        for users, expected in [
            (
                [
                    {"id": "321", "username": "other"},
                    {"id": "123", "username": "nycemergencymgt"},
                ],
                "original_author",
            ),
            ([{"id": "321", "username": "other"}], "unknown_author"),
        ]:
            row["includes"] = {"users": users}
            (result,) = m.monitor([json.dumps(row).encode()], None)
            self.assertEqual(result["reason"], expected)
            self.assertIsNone(result["tagged_draft"])

    def test_url_cli_without_credentials_or_hashtag(self):
        self.embed(
            'Fire &amp; smoke<br>in Austin, TX <a href="https://t.co/demo">Seattle, WA</a>'
        )
        with patch.dict("os.environ", {}, clear=True), patch(
            "monitor.sys.argv", ["monitor.py", "url", self.url]
        ), patch("monitor.sys.stdout", new_callable=io.StringIO) as output, patch(
            "monitor.load_model", return_value=None
        ), patch(
            "bot.classify_tweet", return_value="fire"
        ) as model, patch(
            "monitor.login"
        ) as login:
            m.main()
        model.assert_called_once_with("Fire & smoke in Austin, TX", None)
        login.assert_not_called()
        data = json.loads(output.getvalue())
        self.assertEqual(data["category"], "fire")
        self.assertEqual(data["location"], "Austin, TX")
        self.assertEqual(data["agency"], "Austin Fire Department")
        self.assertEqual(data["would_tag"], "@austinfiredept")
        self.assertFalse(data["sent"])
        self.assertNotIn("smoke", output.getvalue())
        self.client.post.assert_not_called()
        self.client.get.assert_called_once()
        call = self.client.get.call_args
        self.assertEqual(call.args, ("https://publish.x.com/oembed",))
        self.assertFalse(call.kwargs["allow_redirects"])
        self.assertEqual(
            call.kwargs["params"]["url"], "https://x.com/person/status/123"
        )

    def test_reject_bad_links_before_any_request(self):
        for url in [
            "https://x.com.evil.example/user/status/123",
            "https://x.com@evil.example/user/status/123",
            "https://x.com/person",
            "https://x.com/person/status/no",
            "file:///tmp/example",
            "https://x.com/person/status/123/extra",
        ]:
            with self.subTest(url=url), self.assertRaises(m.tweet_url.PostLookupError):
                m.url_preview(url)
        self.client.get.assert_not_called()

    def test_inaccessible_or_invalid_post(self):
        for reply in [
            response(404),
            response(429),
            response(302),
            response(body={"url": "https://x.com/test/status/321", "html": "wrong"}),
            response(body={"url": self.url, "html": "<p>no post</p>"}),
        ]:
            self.client.get.return_value = reply
            with self.assertRaises(m.tweet_url.PostLookupError):
                m.url_preview(self.url)
        self.client.get.side_effect = requests.Timeout()
        with self.assertRaises(m.tweet_url.PostLookupError):
            m.url_preview(self.url)

    def test_unknown_language_or_location(self):
        self.embed("Fuego en Austin, TX", "es")
        with patch("monitor.load_model") as model:
            self.assertEqual(m.url_preview(self.url)["reason"], "review_language")
            self.embed("TEST ONLY. No emergency in Austin, TX.")
            self.assertEqual(m.url_preview(self.url)["status"], "location_test")
            model.assert_not_called()
        self.embed("Fire in Austin")
        with patch("monitor.load_model"), patch(
            "bot.classify_tweet", return_value="fire"
        ):
            result = m.url_preview(self.url)
        self.assertIsNone(result["would_tag"])
        self.assertEqual(result["reason"], "ambiguous_city")

    def test_simulation_with_local_bert(self):
        from disaster import MODEL

        if not (MODEL / "config.json").exists():
            self.skipTest("Local checkpoint required")
        self.embed(
            'TEST ONLY. No emergency. Simulated fire in Austin, TX. <a href="https://x.com/hashtag/RescueSignalSOS">#RescueSignalSOS</a>'
        )
        result = m.url_preview("https://x.com/i/web/status/123")
        self.assertEqual(result["category"], "fire")
        self.assertEqual(result["would_tag"], "@austinfiredept")
        self.assertFalse(result["sent"])

    def test_paste_url_with_tokens_present(self):
        self.embed("Flood in Austin, TX")
        with patch.dict(
            "os.environ", {"X_BEARER_TOKEN": "fake", "X_USER_ACCESS_TOKEN": "fake"}
        ), patch("monitor.sys.argv", ["monitor.py", "url"]), patch(
            "monitor.sys.stdin.isatty", return_value=True
        ), patch(
            "builtins.input", return_value=self.url
        ), patch(
            "monitor.sys.stdout", new_callable=io.StringIO
        ) as output, patch(
            "monitor.load_model"
        ), patch(
            "bot.classify_tweet", return_value="flood"
        ):
            m.main()
        self.assertEqual(json.loads(output.getvalue())["would_tag"], "@AustinHSEM")
        self.assertNotIn("fake", str(self.client.mock_calls))
        self.client.post.assert_not_called()
