import base64
import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desk import ROOT, SECTIONS, collect, cutoff, read, save, validate_story
from render import level, sample_audio
from run import approved, lock, reviewed
from voices import (
    alignment,
    cache_key,
    eleven_request,
    fingerprint,
    profile,
    sentences,
    speech,
)


class Studio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.e = read(ROOT / "example/edition.json")
        self.story = self.e["stories"][0]
        self.text = self.story["script"]
        settings = patch.dict(
            os.environ,
            {
                "ELEVENLABS_VOICE_ID": "testVoiceABC123",
                "ELEVENLABS_API_KEY": "fixture",
                "ELEVENLABS_MODEL": "eleven_v3",
            },
        )
        offline = patch("local_settings.MAC", False)
        offline.start()
        self.addCleanup(offline.stop)
        sites = patch("newsroom.harvest", return_value={"articles": [], "sources": {}})
        sites.start()
        self.addCleanup(sites.stop)
        settings.start()
        self.addCleanup(settings.stop)
        self.p = profile("elevenlabs")

    def test_match_recording(self):
        sample_audio(self.story, profile("piper"))
        self.story["script"] = self.text.replace("छ ", "सात ")
        with self.assertRaises(ValueError):
            sample_audio(self.story, profile("piper"))

    def test_voice_approval(self):
        with self.assertRaises(ValueError):
            approved(self.path, self.p)
        save(
            self.path / "approved-voice.json",
            {"profile": fingerprint(profile("piper"))},
        )
        with self.assertRaises(ValueError):
            approved(self.path, self.p)

    def test_hold_unspoken_numbers(self):
        for token in ("51", "५१", "[happy]", "AI"):
            with self.assertRaises(ValueError):
                sentences(self.text.replace("एकाउन्न", token))

    def test_duplicate_worker(self):
        with lock(self.path):
            with self.assertRaises(ValueError):
                with lock(self.path):
                    pass

    def test_route(self):
        url, d = eleven_request(self.p, self.text)
        self.assertIn("/text-to-speech/testVoiceABC123/with-timestamps", url)
        self.assertEqual(
            d, dict(language_code="ne", model_id="eleven_v3", text=self.text)
        )
        os.environ["ELEVENLABS_MODEL"] = "eleven_v4"
        q = profile("elevenlabs")
        self.assertNotEqual(cache_key(q, self.text), cache_key(self.p, self.text))
        url, d = eleven_request(q, self.text)
        self.assertIn("/text-to-dialogue/with-timestamps", url)
        self.assertEqual(
            d["inputs"], [{"voice_id": self.p["voice"], "text": self.text}]
        )

    def test_timestamps(self):
        n = len(self.text)
        a = {
            "characters": list(self.text),
            "character_start_times_seconds": [i / 20 for i in range(n)],
            "character_end_times_seconds": [(i + 1) / 20 for i in range(n)],
        }
        cues = alignment(sentences(self.text), a)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[-1][1], n / 20)
        a["characters"] = []
        self.assertEqual(alignment(sentences(self.text), a), [])

    def test_lost_reply_is_repeated_once_then_held(self):
        with (
            patch("voices.post", side_effect=TimeoutError) as req,
            patch("voices.time.sleep"),
        ):
            with self.assertRaises(TimeoutError):
                speech(self.p, self.text, self.path)
            self.assertEqual(req.call_count, 2)
            with self.assertRaisesRegex(ValueError, "Interrupted"):
                speech(self.p, self.text, self.path)
            self.assertEqual(req.call_count, 2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg needed")
    def test_mocked_elevenlabs_audio_and_cache(self):
        mp3 = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(ROOT / "example/01.wav"),
                "-f",
                "mp3",
                "-",
            ]
        )
        with patch(
            "voices.post",
            return_value=json.dumps({"audio_base64": base64.b64encode(mp3).decode()}),
        ) as req:
            f, m = speech(self.p, self.text, self.path)
            self.assertTrue(m["timing"].startswith("estimate"))
            self.assertEqual(speech(self.p, self.text, self.path), (f, m))
            level(f, self.path / "normal.wav")
            f.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                speech(self.p, self.text, self.path)
            req.assert_called_once()

    def live_cases(self):
        names = [
            "नदीमा पुल",
            "स्वास्थ्य सेवा",
            "किसानको बजार",
            "संसद् बैठक",
            "विद्यालय भवन",
            "सडक मर्मत",
            "खानेपानी योजना",
            "विश्व सम्मेलन",
            "नयाँ उपग्रह",
            "क्रिकेट मैदान",
        ]
        sections = ["national"] * 7 + ["international", "technology", "sports"]
        stories = []
        for i, title in enumerate(names):
            item = copy.deepcopy(self.story)
            item["title"] = title
            item["section"] = sections[i]
            item["art"] = SECTIONS[sections[i]]["art"][0]
            for j, source in enumerate(item["sources"]):
                source.update(
                    url=source["url"] + "/" + str(i),
                    published_at="2020-12-29T16:00:00+05:45",
                    origin=["Post", "Sports"][j],
                    evidence="fixture",
                )
            stories.append(item)
        return stories

    def test_wire_alias(self):
        item = self.live_cases()[0]
        item["sources"][0]["origin"] = "RSS"
        item["sources"][1]["origin"] = "रासस"
        with self.assertRaises(ValueError):
            validate_story(item, cutoff("2020-12-30"))

    def test_review_and_resume(self):
        web = FakeWeb(self.live_cases())
        with patch("desk.research", side_effect=web) as mock:
            day = "2020-12-30"
            e = collect(day, self.path)
            self.assertEqual(e["stories"], self.live_cases())
            self.assertEqual(collect(day, self.path), e)
            # Five searches and ten fact checks. The second run is free.
            self.assertEqual(mock.call_count, 15)
            save(self.path / "checked.json", {"edition": fingerprint(e)})
            reviewed(self.path, day)
            e["stories"][0]["script"] = self.text.replace("छ ", "सात ")
            save(self.path / "edition.json", e)
            with self.assertRaises(ValueError):
                reviewed(self.path, day)


class FakeWeb:
    """Stands in for desk.research. Serves given stories and approves each one."""

    def __init__(self, stories, reject=()):
        self.waiting = {name: [] for name in SECTIONS}
        for s in stories:
            self.waiting[s["section"]].append(s)
        self.reject = reject

    def __call__(self, prompt, domains):
        if prompt.startswith("Section: "):
            section = prompt.split()[1].rstrip(".")
            size = SECTIONS[section]["batch"]
            batch = self.waiting[section][:size]
            self.waiting[section] = self.waiting[section][size:]
            return {"stories": batch}, [x["url"] for s in batch for x in s["sources"]]
        story = json.loads(prompt.rsplit("\n", 1)[1])
        urls = [x["url"] for x in story["sources"]]
        if story["title"] in self.reject:
            return {"pass": False, "reason": "fixture"}, urls
        checks = [
            {"claim": i, "supported": True, "reason": "fixture", "urls": urls}
            for i, _ in enumerate(story["claims"], 1)
        ]
        return {"pass": True, "checks": checks}, urls


if __name__ == "__main__":
    unittest.main()
