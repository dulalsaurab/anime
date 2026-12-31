"""Offline deployment checks. No vendor calls or user credentials in the suite."""

import contextlib
import copy
import datetime as dt
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import clock
import desk
import local_settings as cfg
import pipeline
import run
import studio
import test_studio
import voices
import youtube
from provider_errors import describe

CHANNEL = "UC" + "Z" * 22
ORIGIN = f"http://127.0.0.1:{studio.PORT}"


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for ctx in (
            patch.dict(
                os.environ,
                {
                    "BIHANI_HOME": str(self.root),
                    "OPENAI_API_KEY": "",
                    "ELEVENLABS_API_KEY": "",
                },
            ),
            patch.object(cfg, "MAC", False),
            patch.object(cfg, "SESSION", {}),
            patch("newsroom.harvest", return_value={"articles": [], "sources": {}}),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.day = pipeline.edition_day()
        self.http = studio.APP.test_client()
        self.form = {
            "OPENAI_API_KEY": "fixture-research-secret",
            "ELEVENLABS_API_KEY": "fixture-speech-secret",
            "voice": "testvoice123456",
            "channel": CHANNEL,
        }
        self.headers = {"X-Bihani": studio.TOKEN, "Origin": ORIGIN}
        self.example = desk.read(desk.ROOT / "example/edition.json")

    def test_local_only(self):
        self.assertEqual(
            self.http.get("/api/state", base_url="http://example.org").status_code, 400
        )
        self.assertEqual(
            self.http.post(
                "/api/settings", base_url=ORIGIN, data=self.form
            ).status_code,
            403,
        )
        self.assertEqual(
            self.http.get("/media/starter/story.json", base_url=ORIGIN).status_code, 404
        )

    def test_settings_do_not_leak(self):
        r = self.http.post(
            "/api/settings", headers=self.headers, base_url=ORIGIN, data=self.form
        )
        self.assertEqual(r.status_code, 200)
        r = self.http.get("/api/state", base_url=ORIGIN)
        self.assertTrue(r.json["config"]["research"])
        for value in ("fixture-research-secret", "fixture-speech-secret"):
            self.assertNotIn(value, r.text)
            self.assertNotIn(value, (self.root / "settings.json").read_text())
        cfg.configure({"ELEVENLABS_API_KEY": ""})
        self.assertEqual(
            cfg.secret("ELEVENLABS_API_KEY"), self.form["ELEVENLABS_API_KEY"]
        )
        cfg.clear()
        self.assertFalse(cfg.status()["speech"])

    def test_google_desktop_only(self):
        with self.assertRaises(ValueError):
            cfg.desktop_client('{"web":{}}')
        data = cfg.desktop_client(
            json.dumps(
                {
                    "installed": {
                        "client_id": "sample.apps.googleusercontent.com",
                        "client_secret": "fixture",
                        "auth_uri": "https://example.org",
                        "token_uri": "https://example.org",
                    }
                }
            )
        )
        self.assertNotIn("example.org", data)
        self.assertIn("https://oauth2.googleapis.com/token", data)

    def test_disconnect_on_channel_change(self):
        cfg.configure(self.form)
        cfg.put("youtube-token", "session")
        self.assertTrue(cfg.status()["connected"])
        cfg.configure({"channel": "UC" + "A" * 22})
        self.assertFalse(cfg.status()["connected"])

    def test_morning_boundary(self):
        utc = dt.datetime(2026, 11, 1, 0, 14, tzinfo=dt.timezone.utc)
        self.assertEqual(pipeline.edition_day(utc), "2026-10-31")
        self.assertEqual(
            pipeline.edition_day(utc + dt.timedelta(minutes=1)), "2026-11-01"
        )

    def test_clock_once_only(self):
        tick = dt.datetime(2026, 1, 2, 6, 3, tzinfo=desk.TZ)
        with patch("clock.action", return_value="done") as fn:
            clock.tick(tick)
            fn.assert_not_called()
            clock.schedule(True)
            clock.tick(tick.replace(hour=5))
            clock.tick(tick.replace(hour=12))
            fn.assert_not_called()
            clock.tick(tick)
            clock.tick(tick.replace(hour=9))
            fn.assert_called_once()
            self.assertEqual(fn.call_args.args[0], "daily")

    def test_clock_retries_failures_with_a_limit(self):
        clock.schedule(True)
        tick = dt.datetime(2026, 1, 2, 6, 3, tzinfo=desk.TZ)
        mark = self.root / "clock/2026-01-02.json"
        with patch("clock.action", side_effect=TimeoutError) as fn:
            for minutes, calls in ((0, 1), (5, 1), (21, 2), (42, 3), (120, 3)):
                with contextlib.suppress(TimeoutError):
                    clock.tick(tick + dt.timedelta(minutes=minutes))
                self.assertEqual(fn.call_count, calls)
        self.assertTrue(desk.read(mark)["message"].startswith("Stopped"))

    def test_clock_recovers_after_a_crash_but_not_a_hold(self):
        clock.schedule(True)
        tick = dt.datetime(2026, 1, 2, 6, 3, tzinfo=desk.TZ)
        with patch("clock.action", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                clock.tick(tick)
        with patch("clock.action", side_effect=desk.Held("few")) as fn:
            with self.assertRaises(desk.Held):
                clock.tick(tick + dt.timedelta(minutes=30))
            clock.tick(tick + dt.timedelta(minutes=90))
            fn.assert_called_once()

    def test_clock_waits_for_the_dashboard(self):
        clock.schedule(True)
        tick = dt.datetime(2026, 1, 2, 6, 3, tzinfo=desk.TZ)
        with patch("clock.action", side_effect=run.Busy("busy")):
            clock.tick(tick)
        self.assertFalse((self.root / "clock/2026-01-02.json").exists())
        with patch("clock.action", return_value="done") as fn:
            with run.lock(self.root / "clock"):
                clock.tick(tick)
            fn.assert_not_called()
            clock.tick(tick)
            fn.assert_called_once()

    def test_failed_api_call_can_retry_after_billing_fix(self):
        cfg.configure(self.form)
        exc = HTTPError(
            "https://api.elevenlabs.io/v1/text-to-speech",
            "402",
            "Payment",
            {},
            io.BytesIO(
                b'{"detail":{"status":"insufficient_credits","message":"private"}}'
            ),
        )
        exc.code = 402
        with patch("voices.post", side_effect=exc):
            with self.assertRaises(HTTPError):
                voices.speech(
                    cfg.narrator(), self.example["stories"][0]["script"], self.root
                )
        self.assertFalse(list(self.root.rglob("pending")))
        msg = describe(exc)
        self.assertIn("insufficient_credits", msg)
        self.assertNotIn("private", msg)

    def test_unverified_origin_blocked_even_with_token(self):
        result = self.http.post(
            "/api/settings",
            base_url=ORIGIN,
            headers={**self.headers, "Origin": "https://example.org"},
            data=self.form,
        )
        self.assertEqual(result.status_code, 403)
        self.assertFalse(cfg.secret("ELEVENLABS_API_KEY"))

    def gather(self, stories, **kw):
        web = test_studio.FakeWeb(stories, **kw)
        with patch("desk.research", side_effect=web) as search:
            return desk.collect(self.day, self.root / "r"), search

    def spare(self, count):
        """Extra national stories that share no headline or link with the fixture."""
        words = "धान मौसम अस्पताल विमान पर्यटन बिजुली कर शिक्षक वन दूध".split()
        extra = []
        for i in range(count):
            s = copy.deepcopy(self.fixture()["stories"][0])
            s["title"] = words[i] + " समाचार " + words[-i - 1]
            for src in s["sources"]:
                src["url"] += f"-spare-{i}"
            extra.append(s)
        return extra

    def test_mix_and_order(self):
        e, _ = self.gather(self.fixture()["stories"] + self.spare(3))
        self.assertEqual(
            [s["section"] for s in e["stories"]],
            ["national"] * 7 + ["international", "technology", "sports"],
        )

    def test_national_covers_an_empty_section(self):
        stories = [
            s for s in self.fixture()["stories"] if s["section"] != "technology"
        ]
        e, _ = self.gather(stories + self.spare(3))
        found = [s["section"] for s in e["stories"]]
        self.assertEqual(len(found), 10)
        self.assertEqual(found.count("national"), 8)

    def test_short_edition(self):
        stories = self.fixture()["stories"]
        e, _ = self.gather(stories, reject=[s["title"] for s in stories[:3]])
        self.assertEqual(len(e["stories"]), 7)

    def test_too_few_stories_are_held(self):
        stories = self.fixture()["stories"]
        with self.assertRaises(desk.Held):
            self.gather(stories, reject=[s["title"] for s in stories[:4]])
        held = desk.read(self.root / "r/desk.json")["held"]
        self.assertIn(["national 1", "Fact review hold"], held)

    def test_garbled_search_does_not_end_the_run(self):
        web = test_studio.FakeWeb(self.fixture()["stories"])

        def flaky(prompt, domains):
            if prompt.startswith("Section: sports"):
                raise ValueError("garbled")
            return web(prompt, domains)

        with patch("desk.research", side_effect=flaky):
            e = desk.collect(self.day, self.root / "r")
        self.assertEqual(len(e["stories"]), 9)

    def test_resume_after_network_failure(self):
        web = test_studio.FakeWeb(self.fixture()["stories"])
        calls = []

        def drop(prompt, domains):
            calls.append(prompt)
            if len(calls) == 8:
                raise URLError("offline")
            return web(prompt, domains)

        with patch("desk.research", side_effect=drop):
            with self.assertRaises(URLError):
                desk.collect(self.day, self.root / "r")
            e = desk.collect(self.day, self.root / "r")
        self.assertEqual(len(e["stories"]), 10)
        self.assertEqual(len(calls), 16)

    def test_research_budget(self):
        with patch.dict(os.environ, {"MAX_RESEARCH_CALLS": "5"}):
            web = test_studio.FakeWeb(self.fixture()["stories"])
            with patch("desk.research", side_effect=web) as search:
                with self.assertRaises(desk.Held):
                    desk.collect(self.day, self.root / "r")
            self.assertEqual(search.call_count, 5)

    def test_section_sources_and_wires(self):
        s = self.fixture()["stories"][0]
        s["sources"][0]["url"] = "https://techcrunch.com/story"
        with self.assertRaisesRegex(ValueError, "not used for this section"):
            desk.validate_story(s, desk.cutoff(self.day))
        s = self.fixture()["stories"][7]
        s["sources"][0]["origin"] = "Reuters"
        s["sources"][1]["origin"] = "Thomson Reuters"
        with self.assertRaisesRegex(ValueError, "wire"):
            desk.validate_story(s, desk.cutoff(self.day))

    def test_network_patience(self):
        def error(code):
            return HTTPError("https://api.openai.com/v1", code, "", {}, io.BytesIO())

        with patch("desk.time.sleep") as nap:
            call = MagicMock(side_effect=[error(503), URLError("x"), "ok"])
            self.assertEqual(desk.patient(call), "ok")
            self.assertEqual(nap.call_count, 2)
            call = MagicMock(side_effect=error(401))
            with self.assertRaises(HTTPError):
                desk.patient(call)
            call.assert_called_once()
            call = MagicMock(side_effect=URLError("x"))
            with self.assertRaises(URLError):
                desk.patient(call, desk.REJECTED, network=False)
            call.assert_called_once()

    def test_old_draft_is_ignored(self):
        e = self.fixture()
        e["stories"] = e["stories"][:5]
        for s in e["stories"]:
            del s["section"]
        folder = self.root / "editions" / self.day
        desk.save(folder / "edition.json", e)
        desk.save(folder / "checked.json", {"edition": voices.fingerprint(e)})
        self.assertIsNone(pipeline.draft(self.day))
        self.assertEqual(self.http.get("/api/state", base_url=ORIGIN).status_code, 200)

    def test_scheduled_handoff(self):
        folder = self.root / "editions" / self.day / "video"
        desk.save(folder / "manifest.json", {})
        send = lambda: pipeline.deliver(folder, self.day, print)
        with patch("youtube.upload", return_value="id1") as up:
            self.assertIn("Connect YouTube", send())
            cfg.configure(self.form)
            cfg.put("youtube-token", "session")
            clock.schedule(True, False)
            self.assertIn("off", send())
            up.assert_not_called()
            clock.schedule(True, True)
            self.assertIn("id1", send())
            desk.save(youtube.receipt(self.day, CHANNEL), {"state": "started"})
            self.assertIn("Already sent", send())
            up.assert_called_once()

    def test_yesterday_is_remembered(self):
        self.assertEqual(pipeline.covered_before(self.day), [])
        last = dt.date.fromisoformat(self.day) - dt.timedelta(days=1)
        desk.save(
            self.root / "editions" / last.isoformat() / "edition.json", self.fixture()
        )
        self.assertEqual(len(pipeline.covered_before(self.day)), 10)

    def test_channel_mismatch(self):
        api = MagicMock()
        api.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "somebody-else"}]
        }
        with self.assertRaises(ValueError):
            youtube.check_channel(api, CHANNEL)
        api.videos.assert_not_called()

    def test_sample_cannot_upload(self):
        with self.assertRaises(ValueError):
            youtube.metadata(self.example, [{}])
        with self.assertRaises(ValueError):
            pipeline.action("upload", params={"confirmed": "PRIVATE"})

    def test_research_failure_keeps_last_good_copy(self):
        cfg.configure(self.form)
        with patch("pipeline.collect", return_value=self.fixture()):
            pipeline.prepare(self.day, print)
        with patch("pipeline.collect", side_effect=ValueError("Hold")):
            with self.assertRaises(ValueError):
                pipeline.prepare(self.day, print, True)
        self.assertEqual(pipeline.draft(self.day), self.fixture())

    def fixture(self):
        case = test_studio.Studio()
        case.story = self.example["stories"][0]
        stories = case.live_cases()
        when = desk.cutoff(self.day) - dt.timedelta(hours=8)
        for s in stories:
            for z in s["sources"]:
                z["published_at"] = when.isoformat()
        return {
            "date": self.day,
            "cutoff": desk.cutoff(self.day).isoformat(),
            "sample": False,
            "stories": stories,
        }

    def test_metadata(self):
        e = self.fixture()
        data = youtube.metadata(e, [{"start": i * 15} for i in range(10)])
        self.assertEqual(
            data["status"], {"privacyStatus": "private", "containsSyntheticMedia": True}
        )
        self.assertEqual(data["snippet"]["description"].count("https://"), 20)

    def test_long_links_do_not_block_metadata(self):
        e = self.fixture()
        for i, s in enumerate(e["stories"]):
            for j, src in enumerate(s["sources"]):
                src["url"] += "/" + f"{i}{j}" + "x" * 700
        short = e["stories"][0]["sources"][0]
        short["url"] = short["url"][:-690]
        with patch("youtube.validate"):
            data = youtube.metadata(e, [{"start": i * 15} for i in range(10)])
        text = data["snippet"]["description"]
        self.assertLessEqual(len(text.encode()), 5000)
        self.assertIn(short["url"], text)
        self.assertGreater(text.count("https://"), 1)
        for s in e["stories"]:
            self.assertIn(s["title"].replace("\n", " "), text)
            for src in s["sources"]:
                self.assertIn(src["name"], text)

    def test_banner_check(self):
        s = self.example["stories"][0]
        desk.check_banner(s, self.day)
        with self.assertRaisesRegex(ValueError, "does not fit"):
            desk.check_banner({**s, "title": "क्ष" * 27}, self.day)
        broken = subprocess.CompletedProcess([], 1, "", "no fonts")
        with patch("desk.subprocess.run", return_value=broken):
            with self.assertRaises(RuntimeError):
                desk.check_banner(s, self.day)

    def test_oversized_copy_is_held_before_fact_check(self):
        e = self.fixture()
        s = e["stories"][0]
        s["title"] = "क्ष" * 27
        with self.assertRaises(desk.Held):
            self.gather([s])
        self.assertFalse(list((self.root / "r").glob("audit-*")))
        held = desk.read(self.root / "r/desk.json")["held"]
        self.assertEqual(held, [["national 1", "Text does not fit the banner"]])

    @unittest.skipUnless(
        os.environ.get("BIHANI_INTEGRATION") == "1",
        "set BIHANI_INTEGRATION=1 to encode ten local clips",
    )
    def test_ten_story_render_and_private_handoff(self):
        cfg.configure(self.form)
        given = self.fixture()
        # Different scripts, so every story needs its own narration.
        numbers = "एक दुई तीन चार पाँच छ सात आठ नौ दस".split()
        for s, word in zip(given["stories"], numbers):
            s["script"] = s["script"].replace("दुई सय", word + " सय")
        # All articles and audio are test fixtures. Never publish this test.
        web = test_studio.FakeWeb(given["stories"])
        mp3 = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(desk.ROOT / "example/01.wav"),
                "-f",
                "mp3",
                "-",
            ]
        )
        import base64

        fake = json.dumps({"audio_base64": base64.b64encode(mp3).decode()})
        with (
            patch("desk.research", side_effect=web) as discover,
            patch("voices.post", return_value=fake) as speech,
        ):
            pipeline.action("generate")
            pipeline.action("generate")
            self.assertEqual(discover.call_count, 15)
            self.assertEqual(speech.call_count, 10)
        folder = pipeline.latest(self.root / "editions" / self.day)
        self.assertEqual(len(desk.read(folder / "timeline.json")), 10)
        self.assertTrue(desk.read(folder / "qa.json")["duration"] > 110)
        api = MagicMock()
        api.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": CHANNEL, "snippet": {"title": "test"}}]
        }
        upload = api.videos.return_value.insert.return_value
        upload.next_chunk.return_value = (
            None,
            {"id": "fixture", "status": {"privacyStatus": "private"}},
        )
        args = {
            "confirmed": "PRIVATE",
            "digest": voices.sha(folder / "manifest.json"),
            "channel": CHANNEL,
        }
        with patch("youtube.current_api", return_value=api):
            with self.assertRaises(ValueError):
                pipeline.action("upload", params={**args, "digest": "wrong"})
            # A session that never opened leaves no receipt, so a retry is allowed.
            upload.resumable_uri = None
            upload.next_chunk.side_effect = ConnectionError
            with self.assertRaisesRegex(ValueError, "did not start"):
                pipeline.action("upload", params=args)
            upload.next_chunk.side_effect = None
            api.videos.return_value.insert.reset_mock()
            pipeline.action("upload", params=args)
            with self.assertRaises(ValueError):
                pipeline.action("upload", params=args)
            api.videos.return_value.insert.assert_called_once()
            self.assertEqual(
                api.videos.return_value.insert.call_args.kwargs["body"]["status"][
                    "privacyStatus"
                ],
                "private",
            )
