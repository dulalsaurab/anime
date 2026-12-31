import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desk import ROOT, collect, cutoff, domain, key, read, validate, validate_story
from run import reviewed


class Test(unittest.TestCase):
    def setUp(self):
        self.e = read(ROOT / "example/edition.json")
        self.s = self.e["stories"][0]

    def test_example(self):
        validate(self.e)

    def test_source_alias(self):
        self.s["sources"][1]["url"] = "https://ekantipur.com/sports/anything"
        with self.assertRaises(ValueError):
            validate(self.e)

    def test_repeated_link(self):
        self.s["sources"][1]["url"] = self.s["sources"][0]["url"] + "?utm_campaign=wire"
        with self.assertRaises(ValueError):
            validate(self.e)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            domain("https://fake.example/x")

    def test_cutoff(self):
        self.assertEqual(
            cutoff("2026-12-30").astimezone(dt.timezone.utc).isoformat(),
            "2026-12-30T00:15:00+00:00",
        )

    def test_live_rejects_one(self):
        self.e["sample"] = False
        with self.assertRaises(ValueError):
            validate(self.e)

    def test_claim(self):
        self.s["claims"][0]["sources"] = [1, 1]
        with self.assertRaises(ValueError):
            validate(self.e)

    def test_review_blocks_example(self):
        with self.assertRaises(ValueError):
            reviewed(ROOT / "example", self.e["date"])

    def live(self):
        self.s["section"] = "sports"
        for i, z in enumerate(self.s["sources"]):
            z.update(
                published_at="2026-12-29T14:00:00+05:45",
                origin="desk" + str(i),
                evidence="Editorial description",
            )

    def test_time(self):
        self.live()
        end = cutoff(self.e["date"])
        validate_story(self.s, end)
        for z in self.s["sources"]:
            z["published_at"] = "2026-12-30T06:02:00+05:45"
        with self.assertRaises(ValueError):
            validate_story(self.s, end)

    def test_wire(self):
        self.live()
        for z in self.s["sources"]:
            z["origin"] = "RSS"
        with self.assertRaises(ValueError):
            validate_story(self.s, cutoff(self.e["date"]))

    def test_missing_search(self):
        self.live()
        with self.assertRaises(ValueError):
            validate_story(
                self.s, cutoff(self.e["date"]), False, {key("https://foo.org/a")}
            )

    def test_hold(self):
        with (
            tempfile.TemporaryDirectory(dir=ROOT) as temp,
            patch("desk.research", return_value=({"stories": []}, [])),
            patch("newsroom.harvest", return_value={"articles": [], "sources": {}}),
        ):
            with self.assertRaises(ValueError):
                collect("2020-12-30", temp)
            self.assertFalse((Path(temp) / "edition.json").exists())


if __name__ == "__main__":
    unittest.main()
