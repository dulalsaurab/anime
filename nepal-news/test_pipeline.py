"""Offline deployment checks. No vendor calls or user credentials in the suite."""

import datetime as dt
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import clock
import desk
import local_settings as cfg
import pipeline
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
            clock.tick(tick.replace(minute=30))
            fn.assert_not_called()
            clock.tick(tick)
            clock.tick(tick)
            fn.assert_called_once()
            self.assertEqual(fn.call_args.args[0], "generate")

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

    def test_candidate_refill(self):
        given = self.fixture()
        urls = [src["url"] for s in given["stories"] for src in s["sources"]]
        replies = [({"stories": []}, []), ({"stories": given["stories"]}, urls)]
        for s in given["stories"]:
            evidence = [i["url"] for i in s["sources"]]
            replies.append(
                (
                    {
                        "pass": True,
                        "checks": [
                            {
                                "claim": i + 1,
                                "supported": True,
                                "reason": "checked",
                                "urls": evidence,
                            }
                            for i, c in enumerate(s["claims"])
                        ],
                    },
                    evidence,
                )
            )
        with patch("desk.research", side_effect=replies):
            self.assertEqual(desk.collect(self.day, self.root, refill=True), given)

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
        data = youtube.metadata(e, [{"start": i * 15} for i in range(5)])
        self.assertEqual(
            data["status"], {"privacyStatus": "private", "containsSyntheticMedia": True}
        )
        self.assertEqual(data["snippet"]["description"].count("https://"), 10)

    def test_long_links_do_not_block_metadata(self):
        e = self.fixture()
        for i, s in enumerate(e["stories"]):
            for j, src in enumerate(s["sources"]):
                src["url"] += "/" + f"{i}{j}" + "x" * 700
        short = e["stories"][0]["sources"][0]
        short["url"] = short["url"][:-690]
        with patch("youtube.validate"):
            data = youtube.metadata(e, [{"start": i * 15} for i in range(5)])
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
        urls = [x["url"] for x in s["sources"]]
        with patch("desk.research", return_value=({"stories": [s]}, urls)) as search:
            with self.assertRaises(ValueError):
                desk.collect(self.day, self.root / "r")
        self.assertEqual(search.call_count, 1)
        held = desk.read(self.root / "r/desk.json")["held"]
        self.assertEqual(held, [[1, "Text does not fit the banner"]])

    @unittest.skipUnless(
        os.environ.get("BIHANI_INTEGRATION") == "1",
        "set BIHANI_INTEGRATION=1 to encode five local clips",
    )
    def test_five_story_render_and_private_handoff(self):
        cfg.configure(self.form)
        given = self.fixture()
        for i, s in enumerate(given["stories"]):
            s["art"] = ("cricket", "river", "nepal", "farm", "parliament")[i]
            s["script"] = s["script"].replace(
                "आर्मीको पहिलो पारी",
                (
                    "आर्मीको पहिलो पारी",
                    "पहिलो पारी",
                    "आर्मीको पारी",
                    "आर्मी क्लबको पारी",
                    "आर्मीको पहिलो इनिङ्स",
                )[i],
            )
        # All articles and audio are test fixtures. Never publish this test.
        urls = [src["url"] for s in given["stories"] for src in s["sources"]]
        replies = [({"stories": given["stories"]}, urls)]
        for s in given["stories"]:
            urls = [i["url"] for i in s["sources"]]
            replies.append(
                (
                    {
                        "pass": True,
                        "checks": [
                            {
                                "claim": i + 1,
                                "supported": True,
                                "reason": "fixture",
                                "urls": urls,
                            }
                            for i, c in enumerate(s["claims"])
                        ],
                    },
                    urls,
                )
            )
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
            patch("desk.research", side_effect=replies) as discover,
            patch("voices.post", return_value=fake) as speech,
        ):
            pipeline.action("generate")
            pipeline.action("generate")
            self.assertEqual(discover.call_count, 6)
            self.assertEqual(speech.call_count, 5)
        folder = pipeline.latest(self.root / "editions" / self.day)
        self.assertEqual(len(desk.read(folder / "timeline.json")), 5)
        self.assertTrue(desk.read(folder / "qa.json")["duration"] > 55)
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
