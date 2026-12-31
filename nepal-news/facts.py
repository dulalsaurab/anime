"""Checks that need no model: exact quotes, and numbers in Nepali or English."""

import re
import unicodedata

WORDS = """0 शून्य|1 एक|2 दुई|3 तीन|4 चार|5 पाँच|6 छ|7 सात|8 आठ|9 नौ|10 दस दश|11 एघार
12 बाह्र|13 तेह्र|14 चौध|15 पन्ध्र|16 सोह्र|17 सत्र|18 अठार अठाह्र|19 उन्नाइस|20 बीस|21 एक्काइस
22 बाइस|23 तेइस|24 चौबीस|25 पच्चीस|26 छब्बीस|27 सत्ताइस|28 अट्ठाइस|29 उनन्तीस|30 तीस|31 एकतीस
32 बत्तीस|33 तेत्तीस|34 चौंतीस|35 पैंतीस|36 छत्तीस|37 सैंतीस|38 अठतीस|39 उनन्चालीस|40 चालीस
41 एकचालीस|42 बयालीस|43 त्रिचालीस|44 चवालीस चौवालीस|45 पैंतालीस|46 छयालीस|47 सतचालीस|48 अठचालीस
49 उनन्चास उनन्पचास|50 पचास|51 एकाउन्न|52 बाउन्न|53 त्रिपन्न|54 चउन्न चवन्न|55 पचपन्न|56 छपन्न
57 सन्ताउन्न|58 अन्ठाउन्न|59 उनन्साठी|60 साठी|61 एकसट्ठी|62 बयसट्ठी बासट्ठी|63 त्रिसट्ठी
64 चौंसट्ठी|65 पैंसट्ठी|66 छयसट्ठी|67 सतसट्ठी|68 अठसट्ठी|69 उनन्सत्तरी|70 सत्तरी|71 एकहत्तर
72 बहत्तर|73 त्रिहत्तर|74 चौहत्तर|75 पचहत्तर|76 छयहत्तर|77 सतहत्तर|78 अठहत्तर|79 उनासी|80 असी
81 एकासी|82 बयासी|83 त्रियासी|84 चौरासी|85 पचासी|86 छयासी|87 सतासी|88 अठासी|89 उनान्नब्बे
90 नब्बे|91 एकान्नब्बे|92 बयान्नब्बे|93 त्रियान्नब्बे|94 चौरान्नब्बे|95 पन्चान्नब्बे पञ्चान्नब्बे
96 छयान्नब्बे|97 सन्तान्नब्बे|98 अन्ठान्नब्बे|99 उनान्सय""".replace("\n", "|")
ENGLISH = """zero one two three four five six seven eight nine ten eleven twelve thirteen
fourteen fifteen sixteen seventeen eighteen nineteen""".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = {
    100: "hundred सय",
    1000: "thousand k हजार",
    10**5: "lakh lakhs लाख",
    10**6: "million m mn",
    10**7: "crore crores करोड",
    10**9: "billion bn अर्ब अरब",
    10**11: "kharba kharab खर्ब खरब",
    10**12: "trillion tn",
}
# These words are usually not numbers: छ is also "is" and सत्र is also "session".
AMBIGUOUS = {"छ", "सत्र"}
COUNTERS = ("जना", "वटा", "महिना", "वर्ष", "दिन", "घण्टा", "विकेट", "प्रतिशत")
SUFFIXES = """भन्दा सम्म देखि बाट लाई वटा जना को का की ले मा ौं ै""".split()
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def fold(word):
    """Accept common spelling variants: long or short i, any nasal mark."""
    word = word.lower().replace("ी", "ि").replace("ई", "इ").replace("ठ्ठ", "ट्ठ")
    return re.sub("[ँं]", "", word)


UNITS = {
    fold(w): int(row.split()[0]) for row in WORDS.split("|") for w in row.split()[1:]
}
UNITS |= {w: i for i, w in enumerate(ENGLISH)}
UNITS |= {w: 20 + 10 * i for i, w in enumerate(TENS)}
SCALE = {fold(w): n for n, names in SCALES.items() for w in names.split()}
KNOWN = UNITS.keys() | SCALE.keys()
ENDINGS = [fold(s) for s in SUFFIXES]


def stem(word):
    word = fold(word)
    for _ in range(3):
        if word in KNOWN:
            return word
        cut = next((s for s in ENDINGS if word.endswith(s) and word != s), None)
        if not cut:
            break
        word = word[: -len(cut)]
    return word


def numbers(text, loose=False):
    """Values stated in the text, so 25 लाख, 2.5 million and पच्चीस लाख are equal.

    loose also returns the parts of a larger number. Use it for source articles.
    The value 1 is left out because "one" is mostly an article, not a count.
    """
    text = unicodedata.normalize("NFC", text).translate(DIGITS)
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    raw = re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+(?:[\u0900-\u097f]+)*|[^\s]", text)
    tokens = [t if t in "-–" or re.match(r"\d", t) else stem(t) for t in raw]
    found = set()
    total, current, after, last = 0, None, False, None

    def flush():
        nonlocal total, current, after, last
        if total or current is not None:
            found.add(total + (current or 0))
        total, current, after, last = 0, None, False, None

    i = 0
    while i < len(tokens):
        t = tokens[i]
        following = tokens[i + 1] if i + 1 < len(tokens) else ""
        if t in AMBIGUOUS and not (
            following in SCALE or raw[i + 1 : i + 2] and raw[i + 1].startswith(COUNTERS)
        ):
            flush()
        elif re.match(r"\d", t) or t in UNITS:
            value = float(t) if re.match(r"\d", t) else UNITS[t]
            if following == "दशमलव":
                part = ""
                i += 2
                while i < len(tokens) and (tokens[i] in UNITS or tokens[i].isdigit()):
                    part += str(UNITS.get(tokens[i], tokens[i]))
                    i += 1
                i -= 1
                value = float(f"{int(value)}.{part or 0}")
            if loose:
                found.add(value)
            if current is None:
                current = value
            elif after or (t in ENGLISH[1:10] and current % 100 in range(20, 100, 10)):
                current += value
                after = False
            else:
                flush()
                current = value
        elif t in SCALE:
            size = SCALE[t]
            if current is None:
                flush()
            elif size == 100:
                current *= 100
                after = True
            else:
                if last and size >= last:
                    found.add(total)
                    total = 0
                total += current * size
                if loose:
                    found.add(current * size)
                current, after, last = None, False, size
        elif t in ("-", "–", "and") and (current is not None or total):
            # twenty-five and two hundred and forty join. 5-7 is a range.
            tens = current and current % 100 in range(20, 100, 10)
            if not (after if t == "and" else tens and following in ENGLISH[1:10]):
                flush()
        else:
            flush()
        i += 1
    flush()
    return {round(float(v), 6) for v in found if v != 1}


def plain(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub("[\u200b-\u200d\ufeff\u00ad]", "", text)
    text = re.sub("[‘’`´]", "'", re.sub("[“”]", '"', text))
    text = re.sub("[‐-―]", "-", text)
    return " ".join(text.split()).casefold()


def quoted(quote, text):
    """The quote must be copied from the article, apart from spacing and marks."""
    quote = plain(quote).strip("\"'. …")
    return len(quote) >= 12 and quote in plain(text)


def overlap(a, b, size=5):
    """Share of the shorter text that also appears in the other, in word runs."""
    runs = []
    for text in (a, b):
        words = re.findall(r"[\w\u0900-\u097f]+", plain(text))
        runs.append({tuple(words[i : i + size]) for i in range(len(words) - size + 1)})
    small = min(map(len, runs))
    return len(runs[0] & runs[1]) / small if small else 0.0
