"""python audiobooks/test_video_queue.py"""
import video_queue as v

def ch(f, h="a", d=600): return {"file": f + ".mp3", "hash": h, "duration": d}
def row(f, h="a"): return {"id": f"{v.SLUG}/{f}", "slug": v.SLUG, "hash": h}
ok = lambda *f: {f"{v.SLUG}/{x}": {"approve"} for x in f}

M = [ch("oba-001"), ch("zep-001"), ch("zep-002")]
D = [row("oba-001"), row("zep-001"), row("zep-002")]
assert v.plan(M, D, ok("oba-001", "zep-001"), set()) == (["oba"], [])                       # zep half approved
assert v.plan(M, D, ok("zep-001", "zep-002"), set()) == ([], [])                            # all approved, but Zephaniah 3 isn't recorded
assert v.plan(M, D, ok("oba-001"), {"oba"}) == ([], [])                                     # posted already
assert v.plan([ch("oba-001", "new")], D, ok("oba-001"), set()) == ([], [])                  # re-recorded, not on the site yet
assert v.plan(M, D, {f"{v.SLUG}/oba-001": {"approve", "problem"}}, set()) == ([], [])       # open problem
assert v.plan([ch("oba-001", d=9000)], D, ok("oba-001"), set()) == ([], ["oba"])            # too long

A = [{"title": "Zephaniah", "name": "zep"}]
m = lambda ch, a=A, l=(): [x["missing"] for x in v.waiting(a, list(l), ch)]
assert m({"YouTube": ["Jude - BSB Audiobook & Readalong"], "Let's Church": []}) == [["YouTube", "Let's Church"]]
assert m({"YouTube": ["Zephaniah -  BSB Audiobook and Read-along"], "Let's Church": []}) == [["Let's Church"]]
assert m({"YouTube": None, "Let's Church": ["Zephaniah - BSB Audio"]}) == [["YouTube"]]
L = [{"title": "Meditations", "name": "m", "sites": {"YouTube"}}]
assert m({"YouTube": [], "Let's Church": []}, [], L) == [["Let's Church"]]                   # linked on BFG counts, though off the feed

# A split book: each part on its own (Michael 2026-12-29)
import bible_parts as b
P = [ch(f"psa-{n:03d}", d=100) for n in range(1, 151)]
PD = [row(f"psa-{n:03d}") for n in range(1, 151)]
part = lambda *r: ok(*(f"psa-{n:03d}" for n in r))
assert v.plan(P, PD, part(*range(1, 73)), set())[0] == ["psa-1-41", "psa-42-72"]
assert v.plan(P, PD, part(*range(1, 73)), {"psa-1-41"})[0] == ["psa-42-72"]
assert v.plan(P, PD, part(*range(1, 41)), set())[0] == []                                   # Psalm 41 not approved
assert v.plan(P[:30], PD, part(*range(1, 73)), set())[0] == []                              # part not fully recorded
for t, c in {"Psalms 1–41 - BSB Audiobook & Readalong": "psa-1-41", "Psalms 1-41   BSB Audiobook and Read-along": "psa-1-41",
             "Zephaniah   BSB Audiobook & Readalong": "zep", "1 Samuel 16–31 - BSB Audio": "1sa-16-31", "All of Grace - Audiobook": None}.items():
    assert b.from_title(t) == c, t
import json, pathlib
for book, chs in json.loads(pathlib.Path("C:/code/confession/shared/data/bsb.json").read_text(encoding="utf-8")).items():
    if book in b.PARTS:                                                                     # every chapter in exactly one part
        assert [n for x, y in b.PARTS[book] for n in range(x, y + 1)] == list(range(1, len(chs) + 1)), book

# The playlist audit
import playlist_audit as a
T = lambda n: (n, f"{n} - BSB Audiobook & Readalong")
E = dict(map(T, ["Ruth", "Jonah", "Jude", "Psalms 1–41", "Psalms 42–72"]))
assert a.problems([T("Ruth"), T("Psalms 1–41"), T("Psalms 42–72"), T("Jonah")], E, "OT") == []
assert a.problems([T("Jude")], E, "NT") == []
bad = a.problems([T("Jonah"), T("Ruth"), T("Jude"), T("Ruth")], E, "OT")
assert any("out of order" in x for x in bad) and any("belong" in x and "Jude" in x for x in bad) and any("twice" in x for x in bad)
assert "missing: Psalms 1–41, Psalms 42–72" in bad and bad[-1] == "right order: Ruth, Psalms 1–41, Psalms 42–72, Jonah"
print("ok")
