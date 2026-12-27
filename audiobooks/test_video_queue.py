"""python audiobooks/test_video_queue.py"""
import video_queue as v

def ch(f, h="a", d=600): return {"file": f + ".mp3", "hash": h, "duration": d}
def row(f, h="a"): return {"id": f"{v.SLUG}/{f}", "slug": v.SLUG, "hash": h}
ok = lambda *f: {f"{v.SLUG}/{x}": {"approve"} for x in f}

M = [ch("oba-001"), ch("zep-001"), ch("zep-002")]
D = [row("oba-001"), row("zep-001"), row("zep-002")]
assert v.plan(M, D, ok("oba-001", "zep-001"), set()) == (["oba"], [])                       # zep half approved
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
print("ok")
