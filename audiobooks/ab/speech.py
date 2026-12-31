"""Turn print text into what the narrator reads.

Rules only, no model: Scripture references spelled for reading, the BSB's plural-you
marker dropped, shouted capitals lowered, Roman numerals in headings turned to numbers,
common abbreviations expanded, and words in lexicon.yaml respelled.

    "(Rom 10:17)"      -> "(Romans 10, verse 17)"
    "(Eph 1:4–5)"      -> "(Ephesians 1, verses 4 to 5)"
    "Luke 1:15, 44"    -> "Luke 1, verses 15 and 44"
    "1 Cor 4:6"        -> "First Corinthians 4, verse 6"
    "Jude 10"          -> "Jude, verse 10"
    "you+"             -> "you"
    "ALL infants"      -> "all infants"   (LORD -> Lord)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
NAMES = json.loads((HERE / "bible_books.json").read_text(encoding="utf-8"))
_META = json.loads((HERE.parents[1] / "public" / "bible" / "bible-tooltips-meta.json").read_text(encoding="utf-8"))
BOOKMAP = _META["bookMap"]                      # "1 cor" -> "1co", "rom" -> "rom", ...
SINGLE = set(_META["singleChapterBooks"])
LEXICON_FILE = HERE.parent / "lexicon.yaml"

# Abbreviations too short or common to trust as a book name in running text.
UNSAFE_BOOKS = {"so", "ex", "am", "is", "job", "mark", "acts", "song", "le", "nu", "ge", "jn", "pm", "s", "k"}

ACRONYMS = {"BSB", "KJV", "ESV", "NASB", "NIV", "NKJV", "CSB", "LSB", "OT", "NT", "USA", "US", "UK",
            "AD", "BC", "TV", "DNA", "NAS", "NET", "RSV", "NRSV", "ASV", "YLT", "LXX", "HCSB", "AV", "MSG", "NLT", "CC0", "ACX", "PCA", "SBC", "ARBCA", "TULIP", "LBCF", "WCF", "OK"}
CAPS_WORDS = {"LORD": "Lord", "GOD": "God", "JEHOVAH": "Jehovah", "YAHWEH": "Yahweh", "I": "I", "A": "a"}

ABBREV = [
    (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\bcf\.", "compare"),
    (r"\bviz\.", "namely"), (r"&c\.?", "et cetera"), (r"\betc\.", "et cetera"),
    (r"\bvs\.", "versus"), (r"\bch\.\s*(?=\d)", "chapter "), (r"\bchs\.\s*(?=\d)", "chapters "),
    (r"\bvol\.\s*(?=\d)", "volume "), (r"\bpp\.\s*(?=\d)", "pages "), (r"\bp\.\s*(?=\d)", "page "),
    (r"\bver\.\s*(?=\d)", "verse "), (r"\bvv\.\s*(?=\d)", "verses "), (r"\bv\.\s*(?=\d)", "verse "),
    (r"\bMr\.", "Mister"), (r"\bMrs\.", "Missus"), (r"\bDr\.", "Doctor"), (r"\bSt\.(?=\s+[A-Z])", "Saint"),
    (r"\bA\.D\.", "A D"), (r"\bB\.C\.", "B C"), (r"§+\s*", "section "), (r"\s&\s", " and "),
    (r"(\d)\s?%", r"\1 percent"),
]

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(s: str) -> int | None:
    s = s.upper()
    if not s or not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", s):
        return None
    total = 0
    for a, b in zip(s, s[1:] + " "):
        v = ROMAN[a]
        total += -v if b != " " and ROMAN.get(b, 0) > v else v
    return total


def _lexicon() -> list:
    if not LEXICON_FILE.exists():
        return []
    data = yaml.safe_load(LEXICON_FILE.read_text(encoding="utf-8")) or {}
    return [(re.compile(rf"\b{re.escape(k)}\b"), v) for k, v in data.items()]


LEXICON = _lexicon()


def book_lexicon(entries: dict | None) -> None:
    """A book's own respellings (books/SLUG.yaml `lexicon:`) replace lexicon.yaml's for the same word; a word
    mapped to itself is said as printed (Joe's narrator says "Sahlm" as "solemn", 2026-12-10)."""
    global LEXICON
    if not entries:
        return
    LEXICON = with_entries(_lexicon(), entries)


def with_entries(base: list, entries: dict | None) -> list:
    """base with these respellings replacing its own for the same words (also a chapter's own, `chapter_lexicon:`)."""
    if not entries:
        return base
    keep = [(pat, v) for pat, v in base if re.sub(r"\\(.)", r"\1", pat.pattern[2:-2]) not in entries]
    return keep + [(re.compile(rf"\b{re.escape(k)}\b"), v) for k, v in entries.items() if k != v]

# Hebrew letter names (Psalm 119's stanzas), all in one system: the Sephardic pronunciation Aleph with Beth uses
# (freehebrew.online/pronunciation; Michael, 2026-12-31). Merriam-Webster's first pronunciations, used before, mixed systems
# ("Dah-leth" but "Tayt", "Eye-in" but "Zah-yin"). Several are English words (He, Pe, Nun, Mem, Shin),
# so they are respelled only as a stanza name: "Part 14. Nun." or "the Nun octet".
HEBREW_LETTERS = {"Aleph": "Ah-lef", "Beth": "Bet", "Gimel": "Ghee-mel", "Daleth": "Dah-let", "He": "Hay",
                  "Waw": "Vahv", "Zayin": "Zah-yin", "Heth": "Khet", "Teth": "Tet", "Yodh": "Yohd",
                  "Kaph": "Kahf", "Lamedh": "Lah-med", "Mem": "Mem", "Nun": "Noon", "Samekh": "Sah-mek",
                  "Ayin": "Ah-yin", "Pe": "Pay", "Tsadhe": "Tsah-dee", "Qoph": "Kohf", "Resh": "Resh",
                  "Shin": "Sheen", "Taw": "Tahv"}
_HEB = "|".join(HEBREW_LETTERS)
HEBREW_RE = re.compile(rf"(?<=Part \d\. )({_HEB})(?=\.)|(?<=Part \d\d\. )({_HEB})(?=\.)"
                       rf"|\b({_HEB})(?= (?:octet|octave|stanza|section)\b)")


def hebrew_letters(t: str) -> str:
    return HEBREW_RE.sub(lambda m: HEBREW_LETTERS[next(g for g in m.groups() if g)], t)

# --- Scripture references -------------------------------------------------------------

WORDING = {
    "en": {"verse": "verse", "verses": "verses", "to": "to", "and": "and", "chapter": "chapter",
           "or": "or", "leads": "leads to", "greater": "is greater than", "psalm": "Psalm"},
    "es": {"verse": "versículo", "verses": "versículos", "to": "al", "and": "y", "chapter": "capítulo",
           "or": "o", "leads": "lleva a", "greater": "es mayor que", "psalm": "Salmo"},
}


def _strip_accents(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


# Book names per language: lower-case key -> code.
BOOKMAPS = {"en": BOOKMAP, "es": {}}
for _code, _b in NAMES.items():
    for _n in (_b["es"]["name"], _strip_accents(_b["es"]["name"]), "Salmo" if _code == "psa" else None):
        if _n:
            BOOKMAPS["es"][_n.lower()] = _code

DASH = r"\s*[–—-]\s*"
VERSES = rf"\d+[ab]?(?:{DASH}\d+[ab]?)?(?:\s*,\s*\d+[ab]?(?:{DASH}\d+[ab]?)?)*"


def _ref_re(keys) -> re.Pattern:
    alt = "|".join(re.escape(k).replace(r"\ ", r"\s?") for k in sorted(keys, key=len, reverse=True))
    return re.compile(
        rf"(?<![\w])(?P<book>{alt})\.?\s+(?P<ch>\d+)"
        rf"(?::(?P<vs>{VERSES})(?:{DASH}(?P<ch2>\d+):(?P<v2>\d+))?)?(?!\w|:\d)",
        re.IGNORECASE)


REF_RES = {lang: _ref_re(m) for lang, m in BOOKMAPS.items()}
BARE_RE = re.compile(rf"(?<=[;,]\s)(?P<ch>\d+):(?P<vs>{VERSES})(?!\w|:\d)")
URL_RE = re.compile(r"\b(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:com|org|net|ing|us|info|io|uk|giving))(?:/[^\s)”\"]*)?", re.I)


def _verses(vs: str, w: dict) -> str:
    vs = re.sub(r"(\d)[ab]\b", r"\1", vs)
    items = [re.sub(DASH, f" {w['to']} ", x.strip()) for x in vs.split(",")]
    word = w["verses"] if len(items) > 1 or f" {w['to']} " in items[0] else w["verse"]
    if len(items) == 1:
        body = items[0]
    elif len(items) == 2:
        body = f"{items[0]} {w['and']} {items[1]}"
    else:
        body = ", ".join(items[:-1]) + f"{',' if w is WORDING['en'] else ''} {w['and']} {items[-1]}"
    return f"{word} {body}"


def _ref(m: re.Match, lang: str) -> str:
    raw = m.group("book")
    if raw[0].islower():                       # book names are capitalised in running text
        return m.group(0)
    w = WORDING[lang]
    key = re.sub(r"\s+", " ", raw.lower().replace(".", "")).strip()
    bm = BOOKMAPS[lang]
    code = bm.get(key) or bm.get(key.replace(" ", "")) or bm.get(_strip_accents(key))
    if not code or (lang == "en" and key in UNSAFE_BOOKS and not m.group("vs")):
        return m.group(0)
    b = NAMES[code] if lang == "en" else NAMES[code][lang]
    ch, vs, ch2, v2 = m.group("ch"), m.group("vs"), m.group("ch2"), m.group("v2")
    name = w["psalm"] if code == "psa" else b["spoken"]
    if code in SINGLE and not vs:              # "Jude 10" is a verse, not a chapter
        return f"{b['spoken']}, {w['verse']} {ch}"
    if not vs:
        return f"{name} {ch}"
    if ch2:
        return f"{name} {ch}, {_verses(vs, w)}, {w['to']} {w['chapter']} {ch2}, {w['verse']} {v2}"
    return f"{name} {ch}, {_verses(vs, w)}"


def scripture(text: str, lang: str = "en") -> str:
    w = WORDING[lang]
    text = REF_RES[lang].sub(lambda m: _ref(m, lang), text)
    return BARE_RE.sub(lambda m: f"{w['chapter']} {m.group('ch')}, {_verses(m.group('vs'), w)}", text)


# --- Everything else --------------------------------------------------------------------

HEAD_ROMAN = re.compile(r"\b(Chapter|Part|Book|Volume|Vol\.|Section|Article|Psalm|Sermon|Lecture|Letter|Question"
                        r"|Capítulo|Parte|Libro|Tomo|Sección|Artículo)\s+([IVXLCDM]+)\b")
LEAD_ROMAN = re.compile(r"^([IVXLC]+)\s*[-–—.:]\s+(?=[A-ZÁÉÍÓÚÑ¿¡])")
CAPS_ES = {"SEÑOR": "Señor", "DIOS": "Dios", "JEHOVÁ": "Jehová"}


def caps(text: str, lang: str = "en") -> str:
    def fix(m):
        w = m.group(0)
        if lang == "es" and w in CAPS_ES:
            return CAPS_ES[w]
        if w in CAPS_WORDS:
            return CAPS_WORDS[w]
        if w in ACRONYMS or roman_to_int(w):
            return w
        return w.lower()
    return re.sub(r"\b[A-ZÁÉÍÓÚÑÜ][A-ZÁÉÍÓÚÑÜ']{1,}\b", fix, text)


def spoken(text: str, kind: str = "p", lang: str = "en") -> str:
    w = WORDING.get(lang, WORDING["en"])
    lang = lang if lang in WORDING else "en"
    t = text
    t = re.sub(r"(?<=\w)\+", "", t)                      # BSB plural-you marker: you+ -> you
    t = re.sub("[​­]", "", t)                   # zero-width space, soft hyphen
    t = HEAD_ROMAN.sub(lambda m: f"{m.group(1)} {roman_to_int(m.group(2)) or m.group(2)}", t)
    if kind == "h":
        t = LEAD_ROMAN.sub(lambda m: f"{roman_to_int(m.group(1)) or m.group(1)}. ", t)
    t = URL_RE.sub(lambda m: m.group(1), t)              # say the site, not the path
    t = re.sub(r"(?<=[A-Za-zÁ-ú])/(?=[A-Za-zÁ-ú])", f" {w['or']} ", t)  # Reformed/Calvinist
    t = re.sub(r"\s*→\s*", f" {w['leads']} ", t)                 # Cause → Effect
    t = re.sub(r"(?<=[A-Za-zÁ-ú]) > (?=[A-Za-zÁ-ú])", f" {w['greater']} ", t)  # God's Law > Fine Gold
    t = scripture(t, lang)
    if lang == "en":
        for pat, rep in ABBREV:
            t = re.sub(pat, rep, t)
    t = caps(t, lang)
    t = re.sub(r"(?<=\d)\s*[–]\s*(?=\d)", f" {w['to']} ", t)  # remaining number ranges
    t = re.sub(r"\[(.*?)\]", r"\1", t)
    if lang == "en":
        t = hebrew_letters(t)
    for pat, rep in LEXICON:
        t = pat.sub(rep, t)
    t = re.sub(r"\s+", " ", t).strip()
    if kind == "h" and t and t[-1] not in ".!?:;":
        t += "."
    return t


def split_long(text: str, limit: int) -> list:
    """Split at sentence ends so no piece is longer than limit characters."""
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?;:”’\"])\s+(?=[“‘\"(A-Z0-9])", text)
    out, cur = [], ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
        while len(cur) > limit:                          # one giant sentence: cut at a comma or space
            cut = max(cur.rfind(", ", 0, limit), cur.rfind(" ", 0, limit))
            out.append(cur[:cut + 1].strip())
            cur = cur[cut + 1:].strip()
    if cur:
        out.append(cur)
    return out
