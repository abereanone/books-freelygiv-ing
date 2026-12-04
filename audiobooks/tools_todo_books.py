"""Write the all-66-books table into TODO.md (between the BOOKS markers). Run after any Bible book changes."""
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parent
html = (ROOT / "bible-voices.html").read_text(encoding="utf-8")
rows = re.findall(r"\['([a-z0-9]{3})','([^']+)',(\d+),(\d+),'([^']*)'", html)
SHORT = {"Man, young": "Young man", "Man, middle-aged": "Middle-aged man", "Man, old": "Older man", "Woman, young": "Young woman", "Woman, older": "Older woman", "God / the LORD": "God"}
cast = dict(re.findall(r"(\w+):\s*\['([^']+)'", html.split("const CAST")[1].split("};")[0]))
cast = {k: SHORT.get(v, v) for k, v in cast.items()}
pool = dict(re.findall(r"(\w+):\s*\['[^']*', 'book', '[^']*', '(\w+)'\]", html))
made = set(re.search(r"const MADE = \[([^\]]*)\]", html).group(1).replace("'", "").replace(" ", "").split(","))
live = {c["file"].split("-")[0] for c in json.loads((ROOT.parent / "data/src/books/berean-standard-bible/audio.json").read_text(encoding="utf-8"))["chapters"]}
special = {
    "psa": "Live; you're checking each psalm",
    "rut": "Next: voices made; pick the women's chorus and OK ruth-notes.md",
    "pro": "Can record now: narrator, or Solomon (your call)",
    "ecc": "Can record now: narrator, or Solomon (your call)",
    "zec": "Can record now: narrator, or an Angel voice for the visions (your call)",
    "isa": "Can record now like Hosea: narrator for oracles, cast in the Hezekiah scenes (36–39)",
    "jer": "Can record now like Hosea: narrator for oracles, cast in the scenes with kings",
    "ezk": "Can record now like Hosea: narrator for oracles",
    "ezr": "Can record now; first person in 7–10: narrator or Ezra's voice (your call)",
    "neh": "Can record now; first-person memoir: narrator or Nehemiah's voice (your call)",
    "sng": "Can record once the women's chorus is saved (Ruth); still needs a picture",
}
out = ["| # | Book | Where it stands | Size (k chars) |", "|---|---|---|---|"]
for i, (code, name, chars, _, who) in enumerate(rows, 1):
    if code in special:
        st = special[code]
    elif code in live:
        st = "**Live**: listen on BFG"
    else:
        need = []
        for w in who.split():
            v = pool.get(w, w)
            label = cast.get(v)
            if v not in made and label and label not in need:
                need.append(label)
        have = []
        for w in who.split():
            label = f"{cast[w]} ({cast[pool[w]].lower()})" if w in pool else cast.get(w)
            if label and label not in have:
                have.append(label)
        st = ("Waits on voices: " + ", ".join(need)) if need else ("Voices all made: " + "; ".join(have))
    out.append(f"| {i} | {name} | {st} | {int(chars) / 1000:.0f} |")
table = "\n".join(out)
p = ROOT / "TODO.md"
s = p.read_text(encoding="utf-8")
block = "<!-- BOOKS -->\n## All 66 books\n\n" + table + "\n<!-- /BOOKS -->"
s = re.sub(r"<!-- BOOKS -->.*<!-- /BOOKS -->", block, s, flags=re.S) if "<!-- BOOKS -->" in s else s.rstrip() + "\n\n" + block + "\n"
p.write_text(s, encoding="utf-8", newline="\n")
print(table)
