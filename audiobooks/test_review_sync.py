"""python audiobooks/test_review_sync.py"""
import unittest

from review_sync import Approved, plan, videos

DOC = "# Approved by ear\n\n## Psalms (BSB)\n- 1: 2026-12-20\n- 3: 2026-12-20, Josh\n\n## Jonah (BSB)\n- 1-4: on YouTube\n"


def ch(code, n, h="new"):
    return {"id": f"b/{code}-{n:03d}", "code": code, "number": n, "n": n, "title": f"{code} {n}", "file": f"{code}-{n:03d}.mp3", "duration": 60.0, "hash": h}


def rev(cid, kind, name="Josh", h="new", at=None, note=""):
    return {"chapter": cid, "hash": h, "name": name, "kind": kind, "at": at, "note": note, "created": "2026-12-27T03:00:00.000Z"}


def run(manifest, db, reviews, live=True):
    a = Approved(DOC)
    return (a, *plan(manifest, [{"id": c["id"], "hash": h, "ord": c["n"]} for c, h in db], reviews, a, lambda c: live))


class Sync(unittest.TestCase):
    def test_unchanged_text(self):
        self.assertEqual(Approved(DOC).text(), DOC)

    def test_first_sync_sends_existing_approvals_as_michael(self):
        c = ch("psa", 1)
        a, sql, _, _ = run([c], [], [])
        self.assertEqual(len(sql), 2)
        self.assertIn("'Michael', 'approve', 'list', '2026-12-20T17", sql[1])
        self.assertEqual(a.text(), DOC)

    def test_new_recording_comes_off_the_list_and_is_not_reapproved(self):
        c = ch("jon", 2)
        a, sql, _, _ = run([c], [(c, "old")], [rev(c["id"], "approve", h="old")])
        self.assertEqual(len(sql), 1)
        self.assertIn("- 1: on YouTube\n- 3-4: on YouTube\n", a.text())

    def test_not_on_r2_yet_changes_nothing(self):
        c = ch("psa", 1)
        a, sql, _, _ = run([c], [(c, "old")], [], live=False)
        self.assertEqual((sql, a.text()), ([], DOC))

    def test_site_approval_joins_in_order_with_eastern_date(self):
        c = ch("psa", 2)
        a, sql, _, _ = run([c], [(c, "new")], [rev(c["id"], "approve")])
        self.assertIn("- 1: 2026-12-20\n- 2: 2026-12-26, Josh\n- 3:", a.text())
        self.assertEqual(sql, [])

    def test_new_book_section(self):
        c = ch("hos", 1)
        a, *_ = run([c], [(c, "new")], [rev(c["id"], "approve")])
        self.assertTrue(a.text().endswith("\n\n## Hosea (BSB)\n- 1: 2026-12-26, Josh\n"))

    def test_undone_on_the_site(self):
        c = ch("psa", 3)
        a, sql, _, _ = run([c], [(c, "new")], [])
        self.assertEqual(sql, [])
        self.assertNotIn("- 3:", a.text())

    def test_problem_goes_to_the_fix_list(self):
        c = ch("psa", 1)
        a, sql, fixes, _ = run([c], [(c, "new")], [rev(c["id"], "approve"), rev(c["id"], "problem", at=70.4, note="stray\nsound")])
        self.assertEqual(fixes, ["- psa 1 (psa-001.mp3) at 1:10: stray sound (Josh)"])
        self.assertNotIn("- 1: 2026", a.text())


    def test_videos(self):
        db = [{"id": f"video/{c}", "slug": "video", "title": c, "hash": "new"} for c in ("jas", "heb", "lam")]
        fixes, ready = videos(db, [rev("video/jas", "approve"), rev("video/heb", "approve"), rev("video/heb", "problem", at=5, note="n"), rev("video/lam", "approve", h="old")])
        self.assertEqual(fixes, ["- Video: heb (video/heb) at 0:05: n (Josh)"])
        self.assertEqual(len(ready), 1)
        self.assertIn("jas, approved by Josh", ready[0])


unittest.main()
