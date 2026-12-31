"""Offline checks for the article reader, the writer and the fact helpers."""

import copy
import datetime as dt
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import desk
import newsroom
import writer
from facts import numbers, overlap, quoted

DAY = "2020-12-30"
END = desk.cutoff(DAY)
WORDS = "नदीमा पुल|स्वास्थ्य सेवा|किसानको बजार|संसद् बैठक|विद्यालय भवन|सडक मर्मत|खानेपानी योजना|बिजुली महसुल|वन संरक्षण|दूध उत्पादन".split(
    "|"
)


def article(i, publisher, name, url, text, hours=5, exact=True):
    return {
        "id": i,
        "name": name,
        "url": url,
        "publisher": publisher,
        "title": text[:60],
        "published_at": (END - dt.timedelta(hours=hours)).isoformat(),
        "exact": exact,
        "origin": name,
        "text": text,
    }


class Facts(unittest.TestCase):
    def test_numbers(self):
        for text, expected in {
            "दुई सय एकचालीस रनमा": {241},
            "two hundred and forty-one people": {241},
            "पच्चीस लाख रुपैयाँ": {2500000},
            "2.5 million": {2500000},
            "१ करोड २५ लाख": {12500000},
            "चार दशमलव पाँच प्रतिशत": {4.5},
            "पैँतीस": {35},
            "५-७ जना": {5, 7},
            "भएको छ। उनले छ विकेट लिए": {6},
            "सयौँ मानिस": set(),
            "संसद्को सत्र": set(),
            "2 lakh and 5 people": {200000, 5},
        }.items():
            self.assertEqual(numbers(text), expected, text)

    def test_quotes_and_copies(self):
        self.assertTrue(quoted("said the  “bridge” opened", 'He said the "bridge" opened.'))
        self.assertFalse(quoted("the bridge had collapsed", "The bridge opened."))
        text = "one two three four five six seven eight nine ten"
        self.assertGreater(overlap(text, "intro " + text), 0.9)
        self.assertEqual(overlap(text, "entirely different words are in this one"), 0)


class Reader(unittest.TestCase):
    def test_times(self):
        def when(page, address="https://kathmandupost.com/a", hint=None, local=True):
            return newsroom.published(page, address, hint, local, dt.date(2026, 12, 31))

        stamp, exact = when('{"datePublished": "2026-12-31 07:12:58"}')
        self.assertEqual((stamp.hour, stamp.tzinfo, exact), (7, desk.TZ, True))
        # A foreign site without a zone is not an exact time.
        self.assertEqual(when('{"datePublished":"2026-12-31 07:12"}', local=False)[0], None)
        stamp, exact = when(
            "Published at : December 30, 2026 <b>Updated at : December 30, 2026 07:17"
        )
        self.assertEqual((stamp.hour, exact), (7, True))
        stamp, exact = when("", "https://kathmandupost.com/national/2026/12/30/story")
        self.assertEqual((stamp.date().day, exact), (30, False))
        page = "बिहीबार, पुस १६, २०८३ <i>प्रकाशित मिति: बुधबार, पुस १५, २०८३</i>"
        self.assertEqual(when(page)[0].date(), dt.date(2026, 12, 30))
        self.assertEqual(when("no date here"), (None, False))

    def test_feeds_and_links(self):
        feed = b"""<rss><channel><item><title><![CDATA[A & B]]></title>
        <link>https://bbc.com/x?at_medium=RSS&amp;id=2</link>
        <pubDate>Wed, 30 Dec 2026 01:16:12 GMT</pubDate></item></channel></rss>"""
        ((link, title, stamp),) = newsroom.parse_feed(feed)
        self.assertEqual(title, "A & B")
        self.assertEqual(stamp.utcoffset(), dt.timedelta(hours=5, minutes=45))
        self.assertEqual(newsroom.clean(link), "https://bbc.com/x?id=2")
        page = b"""<a href="/news/one-two-three-four">x</a><a href="/politics/406049">y</a>
        <a href="/about">z</a><a href="https://ads.example/one-two-three-four/1">ad</a>"""
        links = [r[0] for r in newsroom.parse_page(page, "https://www.setopati.com/")]
        self.assertEqual(len(links), 2)

    def test_robots_are_respected(self):
        for reply, allowed in (
            (("", b"User-agent: *\nDisallow: /", "utf-8"), False),
            (("", b"User-agent: *\nDisallow: /admin", "utf-8"), True),
            (HTTPError("u", 403, "", {}, io.BytesIO()), False),
            (HTTPError("u", 404, "", {}, io.BytesIO()), True),
        ):
            newsroom.LOCAL.rules = {}
            with patch("newsroom.fetch", side_effect=[reply]):
                self.assertEqual(newsroom.permitted("https://a.example/n"), allowed)
        newsroom.LOCAL.rules = {}

    def test_one_broken_site_does_not_stop_the_rest(self):
        def visit(name, plan, end):
            if name == "Ratopati":
                raise RuntimeError("layout changed")
            return [], {"articles": 0, "problem": "offline"}

        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "a.json"
            with patch("newsroom.read_source", side_effect=visit):
                result = newsroom.harvest(END, file)
            self.assertFalse(file.exists())
        self.assertEqual(result["sources"]["Ratopati"]["problem"], "RuntimeError")

    def test_groups_need_independent_fresh_reports(self):
        body = "alpha beta gamma delta epsilon zeta eta theta iota kappa"
        rows = [
            article(1, "A", "A", "https://setopati.com/1", body),
            article(2, "B", "B", "https://ratopati.com/2", "x " + body),
            article(3, "C", "C", "https://ekantipur.com/3", "wholly separate report here"),
            article(4, "D", "D", "https://techcrunch.com/4", "another separate report"),
        ]
        by_id = {a["id"]: a for a in rows}
        # A copied report, or a publisher outside the section, is not a second source.
        self.assertIsNone(newsroom.eligible([1, 2], "national", by_id, END))
        self.assertIsNone(newsroom.eligible([1, 4], "national", by_id, END))
        self.assertEqual(len(newsroom.eligible([1, 3, 99], "national", by_id, END)), 2)
        for a in rows:
            a["published_at"] = (END - dt.timedelta(hours=30)).isoformat()
        self.assertIsNone(newsroom.eligible([1, 3], "national", by_id, END))


class Editor:
    """Stands in for the model: groups each pair of articles and approves drafts."""

    def __init__(self, story, sections, bad_first=(), reject=()):
        self.story, self.sections = story, sections
        self.bad_first, self.reject = bad_first, reject
        self.calls = []

    def __call__(self, prompt, domains):
        self.calls.append((prompt, domains))
        if domains is not None:
            return {"stories": []}, []
        if prompt.startswith("Group these"):
            groups = [
                {"section": s, "event": str(i), "importance": 5, "ids": [2 * i, 2 * i + 1]}
                for i, s in enumerate(self.sections)
            ]
            return {"groups": groups}, []
        i = int(prompt.split("EVENT-")[1].split()[0])
        if prompt.startswith("Fact check"):
            checks = [
                {"claim": n, "supported": True, "reason": "ok"}
                for n in range(1, len(self.story["claims"]) + 1)
            ]
            return {"pass": i not in self.reject, "reason": "x", "checks": checks}, []
        s = copy.deepcopy(self.story)
        s["title"] = WORDS[i]
        fixed = "A first draft had these problems" in prompt
        quote = "missing words here" if i in self.bad_first and not fixed else None
        for c in s["claims"]:
            c["evidence"] = [
                {"article": n, "quote": quote or f"report {n} of EVENT-{i} says"}
                for n in (1, 2)
            ]
        return {"stories": [s]}, []


class FromSites(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.story = desk.read(desk.ROOT / "example/edition.json")["stories"][0]
        for name in ("sources", "art"):
            del self.story[name]
        self.sections = ["national"] * 7 + ["international", "technology", "sports"]

    def collect(self, editor, count=10, **kw):
        rows = []
        for i in range(count):
            for n, (name, site) in enumerate(
                (("Setopati", "setopati.com"), ("Ratopati", "ratopati.com")), 1
            ):
                body = f"report {n} of EVENT-{i} says " + (
                    "six wickets fell, then 51 runs came before 241 all out"
                    if n == 1
                    else "the total was 241 with 51 from Sharki and 6 victims"
                )
                rows.append(
                    article(2 * i + n - 1, name, name, f"https://{site}/n/{i}", body)
                )
        found = {"articles": rows, "sources": {}}
        with (
            patch("newsroom.harvest", return_value=found),
            patch("desk.research", side_effect=editor),
        ):
            return desk.collect(DAY, self.out, **kw)

    def test_full_edition_without_web_search(self):
        editor = Editor(self.story, self.sections)
        e = self.collect(editor)
        self.assertEqual([s["section"] for s in e["stories"]], self.sections)
        self.assertTrue(all(domains is None for _, domains in editor.calls))
        self.assertEqual(len(editor.calls), 21)
        self.assertEqual(e["stories"][0]["sources"][0]["origin"], "Setopati")
        self.collect(editor)
        self.assertEqual(len(editor.calls), 21)

    def test_problem_is_sent_back_once(self):
        editor = Editor(self.story, self.sections, bad_first=[0])
        self.collect(editor)
        fixes = [p for p, _ in editor.calls if "quote not found" in p]
        self.assertEqual(len(fixes), 1)

    def test_web_search_is_the_backup(self):
        editor = Editor(self.story, self.sections, reject=[0, 1])
        e = self.collect(editor, covered=["हिजोको खबर"])
        self.assertEqual(len(e["stories"]), 8)
        searches = [p for p, domains in editor.calls if domains]
        self.assertTrue(searches)
        self.assertTrue(all("हिजोको खबर" in p for p in searches))

    def test_concerns(self):
        articles = [
            article(1, "A", "A", "https://setopati.com/1", "Police said 12 people were hurt"),
            article(2, "B", "B", "https://ratopati.com/2", "Officials said 15 were injured"),
        ]
        claims = [
            {
                "fact": "12 people were hurt",
                "evidence": [
                    {"article": 1, "quote": "12 people were hurt"},
                    {"article": 2, "quote": "12 were injured there"},
                ],
            }
        ]
        s = writer.build(
            {"stories": [{**self.story, "claims": claims}]}, "national", articles
        )
        found = " / ".join(writer.concerns(s, articles))
        self.assertIn("quote not found in source 2", found)
        self.assertIn("12 is not in two of its sources", found)
        self.assertIn("script: 241 does not match", found)


if __name__ == "__main__":
    unittest.main()
