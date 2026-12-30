"""Self-contained local review UI. Script and source content are untrusted."""

from html import escape as esc
from string import Template

from desk import ROOT


def review_page(e, track, report, folder):
    rows = []
    for n, (s, meta) in enumerate(zip(e["stories"], track), 1):
        cues = "".join(
            f'<button data-from="{meta["start"] + a:.3f}" data-until="{meta["start"] + b:.3f}"><small>▶ &nbsp;{meta["start"] + a:04.1f}s</small><span lang="ne">{esc(line)}</span></button>'
            for a, b, line in meta["cues"]
        )
        evidence = ""
        for i, x in enumerate(s["sources"], 1):
            stamp = x.get("published_at", x.get("day", ""))
            evidence += f'<p><a target="_blank" rel="noopener noreferrer" href="{esc(x["url"])}">{i} · {esc(x["name"])} ↗</a> &nbsp; {esc(stamp)}<br>{esc(x.get("evidence", ""))}</p>'
        facts = "".join(
            f"<li>{esc(c['fact'])} <b>[{', '.join(map(str, c['sources']))}]</b></li>"
            for c in s["claims"]
        )
        rows.append(
            f'<article><div class="label">{n:02} &nbsp; / &nbsp; {esc(s["category"])} &nbsp; · &nbsp; {esc(meta["timing"])}</div><h2 lang="ne">{esc(s["title"])}</h2>{cues}<details><summary>Check claims and sources</summary><ul>{facts}</ul>{evidence}<p class="note">{esc(s["note"])}</p></details></article>'
        )
    html = Template((ROOT / "review.tpl").read_text()).substitute(
        date=esc(e["date"]),
        voice=esc(report["narrator"]),
        model=esc(report["model"]),
        dur=report["duration"],
        level=report["loudness_LUFS"],
        stories="".join(rows),
        badge="ARCHIVE SAMPLE" if e["sample"] else "DRAFT",
    )
    (folder / "review.html").write_text(html, encoding="utf8")
