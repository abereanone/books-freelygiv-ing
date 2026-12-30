"""python audiobooks/test_bible_add.py: the commit-and-push step, against throwaway repos (nothing leaves this computer)."""
import json
import subprocess
import tempfile
from pathlib import Path

from bible_add import PUSHED, publish, recordings


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def write(repo, files):
    (repo / PUSHED[0]).write_text(json.dumps({"chapters": [{"file": f, "hash": h} for f, h in files.items()]}), encoding="utf-8")


def yes(c):
    return True


# both lists read the same; a gap in the confession site's list is a chapter not recorded
assert recordings('{"chapters": [{"file": "ezk-002.mp3", "hash": "b"}]}') == recordings('{"ezk": [null, "b"]}') == {"ezk-002.mp3": "b"}

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    d = Path(d)
    git(d, "init", "--quiet", "--bare", "-b", "main", "origin.git")
    git(d, "clone", "--quiet", "origin.git", "repo")
    repo = d / "repo"
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("core.autocrlf", "false")):
        git(repo, "config", k, v)
    for p in PUSHED:
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text("x\n")
    write(repo, {"a": "1"})
    (repo / "other.txt").write_text("1")
    git(repo, "checkout", "--quiet", "-B", "main")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "start")
    git(repo, "push", "--quiet", "-u", "origin", "main")

    def origin():
        return git(d / "origin.git", "rev-parse", "main")

    # a new chapter goes up; another session's staged file stays staged and unpushed
    (repo / "other.txt").write_text("2")
    git(repo, "add", "other.txt")
    write(repo, {"a": "1", "b": "1"})
    assert publish(repo, PUSHED, "m", yes) is None
    assert git(d / "origin.git", "show", "--format=", "--name-only", "main").split() == [PUSHED[0]]
    assert git(repo, "status", "--porcelain") == "M  other.txt\n"
    before = origin()
    assert publish(repo, PUSHED, "m", yes) is None and origin() == before   # nothing new

    # refused, with nothing committed: a dropped chapter, a recording missing from R2
    write(repo, {"b": "1"})
    assert "drop" in publish(repo, PUSHED, "m", yes)
    write(repo, {"a": "1", "b": "2"})
    assert "not on R2: b" in publish(repo, PUSHED, "m", lambda c: False)
    assert origin() == before == git(repo, "rev-parse", "HEAD")

    # an audio-only commit whose push failed earlier goes up on the next run
    git(repo, "commit", "--quiet", "-m", "audio", "--", PUSHED[0])
    assert publish(repo, PUSHED, "m", yes) is None and origin() == git(repo, "rev-parse", "HEAD")

    # another session's commit stops it
    before = origin()
    git(repo, "commit", "--quiet", "-m", "their work")
    write(repo, {"a": "1", "b": "3"})
    assert "their work" in publish(repo, PUSHED, "m", yes) and origin() == before

    # so does being behind GitHub, or on another branch
    git(repo, "push", "--quiet")
    git(repo, "reset", "--quiet", "--soft", "HEAD~1")
    assert "GitHub has" in publish(repo, PUSHED, "m", yes)
    git(repo, "checkout", "--quiet", "-b", "side")
    assert "side" in publish(repo, PUSHED, "m", yes)
print("ok")
