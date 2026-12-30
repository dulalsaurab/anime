"""Measure each narration, produce one static card per story and check the final MP4."""

import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

from desk import ROOT, check, read, save, validate
from review_page import review_page
from voices import duration, fingerprint, profile, sentences, sha, speech


def run(*args):
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", *map(str, args)],
        check=True,
    )


def timer(s):
    n = round(s * 1000)
    return f"{n // 3600000:02}:{n // 60000 % 60:02}:{n // 1000 % 60:02},{n % 1000:03}"


def metrics(path):
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-i",
            str(path),
            "-vn",
            "-af",
            "loudnorm=I=-16:TP=-1.8:LRA=9:print_format=json",
            "-f",
            "null",
            "-",
        ],
        check=True,
        stderr=subprocess.PIPE,
        text=True,
    ).stderr
    d = json.loads(result[result.rindex("{") : result.rindex("}") + 1])
    return {
        k: float(d[k])
        for k in ["input_i", "input_lra", "input_thresh", "input_tp", "target_offset"]
    }


def level(src, dst):
    d = metrics(src)
    check(
        all(math.isfinite(v) for v in d.values()) and d["input_i"] > -55,
        "Silent or extremely quiet narration",
    )
    filt = "loudnorm=I=-16:TP=-1.8:LRA=9:measured_I={input_i}:measured_LRA={input_lra}:measured_TP={input_tp}:measured_thresh={input_thresh}:offset={target_offset}:linear=true".format(
        **d
    )
    run("-i", src, "-af", filt, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", dst)
    check(abs(duration(src) - duration(dst)) < 0.06, "Leveling changed timing")


def sample_audio(story, p):
    check(p == profile("piper"), "The bundled audio uses Chitwan")
    path = ROOT / "example/01.wav"
    meta = read(ROOT / "example/timing.json")
    check(
        sha(path) == meta["digest"]
        and [q[2] for q in meta["cues"]] == sentences(story["script"]),
        "The included audio no longer matches the script",
    )
    return path, meta


def check_output(file, expected):
    r = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(file),
            ]
        )
    )
    v, a, cc = r["streams"]
    check(
        (v["codec_name"], v["width"], v["height"], a["codec_name"], cc["codec_name"])
        == ("h264", 1920, 1080, "aac", "mov_text"),
        "Encoding mismatch",
    )
    check(
        max(abs(float(stream["duration"]) - expected) for stream in (v, a, r["format"]))
        < 0.12,
        "A/V duration mismatch",
    )
    run("-i", file, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
    m = metrics(file)
    check(
        -18 <= m["input_i"] <= -14 and m["input_tp"] < -0.1,
        "Check final loudness or clipping",
    )
    return {
        "duration": float(r["format"]["duration"]),
        "loudness_LUFS": m["input_i"],
        "true_peak_dBTP": m["input_tp"],
        "resolution": "1920x1080",
        "decode": "pass",
    }


def imported_audio(file, story, target):
    # Input is a local MP3 exported by the reader. Restrict input protocols and duration.
    run(
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        "mp3",
        "-i",
        file,
        "-vn",
        "-t",
        81,
        "-ac",
        1,
        "-ar",
        48000,
        "-c:a",
        "pcm_s16le",
        target,
    )
    total = duration(target)
    check(2 < total <= 80, "Each recording must be between 2 and 80 seconds.")
    lines = sentences(story["script"])
    words = sum(len(q.split()) for q in lines)
    check(
        35 <= words * 60 / total <= 300,
        "The recording length does not match this script.",
    )
    cursor = 0
    cues = []
    for q in lines:
        end = cursor + total * len(q.split()) / words
        cues.append([cursor, end, q])
        cursor = end
    return target, {"cues": cues, "timing": "estimate — review imported audio"}


def build(e, p, root, fixture=False, imports=None, progress=lambda msg: None):
    check((imports is not None) == (p["provider"] == "import"), "Wrong audio mode")
    if imports is not None:
        check(
            p["files"] == [sha(f) for f in imports]
            and len(imports) == len(e["stories"]),
            "One MP3 per story required",
        )
    validate(e)
    check(
        not fixture or (e["sample"] and p["provider"] == "piper"),
        "Recorded narration is sample-only",
    )
    for s in e["stories"]:
        sentences(s["script"])
    root = Path(root).resolve()
    key = fingerprint([e, p, fixture])[:12]
    parent = root / ("samples" if e["sample"] else e["date"])
    parent.mkdir(parents=True, exist_ok=True)
    out = parent / (p["provider"] + "-" + key)
    if out.exists():
        verify(out)
        return out
    with tempfile.TemporaryDirectory(prefix=".render-", dir=parent) as temp:
        path = Path(temp)
        save(path / "edition.json", e)
        progress("Typesetting Nepali banners")
        subprocess.run(["node", str(ROOT / "card.cjs"), str(path)], check=True)
        track = []
        t = 0
        parts = []
        audio = []
        sub = []
        for i, s in enumerate(e["stories"], 1):
            stem = f"{i:02}"
            fn = path / (stem + ".wav")
            progress(f"Preparing narration and video · {i} of {len(e['stories'])}")
            if imports is not None:
                src, m = imported_audio(imports[i - 1], s, path / "import.wav")
            elif fixture:
                src, m = sample_audio(s, p)
            else:
                src, m = speech(p, s["script"], root / ".audio")
            level(src, fn)
            if imports is not None:
                src.unlink()
            secs = duration(fn)
            length = math.ceil((secs + 0.44) * 25) / 25
            clip = path / (stem + ".mp4")
            pcm = path / (stem + ".pcm")
            run(
                "-loop",
                "1",
                "-framerate",
                "25",
                "-i",
                path / (stem + ".png"),
                "-frames:v",
                round(length * 25),
                "-pix_fmt",
                "yuv420p",
                "-c:v",
                "libx264",
                "-threads",
                "4",
                "-crf",
                "16",
                "-preset",
                "veryfast",
                "-tune",
                "stillimage",
                "-an",
                clip,
            )
            run("-i", fn, "-af", "apad", "-t", length, "-f", "s16le", pcm)
            audio.append(pcm.read_bytes())
            pcm.unlink()
            parts.append("file '" + clip.name + "'")
            for start, stop, x in m["cues"]:
                sub.append(
                    f"{len(sub) + 1}\n{timer(start + t)} --> {timer(stop + t)}\n{x}\n"
                )
            track.append(
                {
                    "start": t,
                    "seconds": length,
                    "timing": m["timing"],
                    "cues": m["cues"],
                    "image": stem + ".png",
                    "audio": stem + ".wav",
                }
            )
            t = round(t + length, 3)
        (path / "paths.txt").write_text("\n".join(parts) + "\n")
        (path / "sound.pcm").write_bytes(b"".join(audio))
        (path / "captions.ne.srt").write_text("\n".join(sub), encoding="utf8")
        file = path / "bulletin.mp4"
        run(
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            path / "paths.txt",
            "-f",
            "s16le",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-i",
            path / "sound.pcm",
            "-i",
            path / "captions.ne.srt",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:s:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-c:s",
            "mov_text",
            "-metadata:s:s:0",
            "language=nep",
            "-disposition:s:0",
            "0",
            "-movflags",
            "+faststart",
            file,
        )
        for f in [
            "paths.txt",
            "sound.pcm",
            *[f"{i + 1:02}.mp4" for i in range(len(track))],
        ]:
            (path / f).unlink()
        save(path / "timeline.json", track)
        progress("Checking playback, timing and sound levels")
        report = check_output(file, t)
        report.update(
            narrator=p["provider"],
            model=p["model"],
            profile_digest=fingerprint(p),
            sample=e["sample"],
            recorded_example=fixture,
        )
        save(path / "qa.json", report)
        review_page(e, track, report, path)
        if not e["sample"]:
            from youtube import metadata

            save(path / "youtube.json", metadata(e, track))
        save(path / "manifest.json", {f.name: sha(f) for f in path.iterdir()})
        os.rename(path, out)
    return out


def verify(out):
    m = read(out / "manifest.json")
    check(
        {
            "bulletin.mp4",
            "edition.json",
            "timeline.json",
            "review.html",
            "qa.json",
            "captions.ne.srt",
        }
        <= m.keys(),
        "Incomplete package",
    )
    for k, v in m.items():
        check(
            Path(k).name == k and (out / k).is_file() and sha(out / k) == v,
            "Changed or missing file " + k,
        )
    return check_output(
        out / "bulletin.mp4", sum(x["seconds"] for x in read(out / "timeline.json"))
    )
