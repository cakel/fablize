#!/usr/bin/env python3
"""Inline Python that edits a file is a change, however it reaches the path.

  1. An in-place rewrite (`open(p, "r+b")`), "wt" and `Path(p).open("w")` were not
     seen as writes, so the edit was no change and its own `assert` verified it.
  2. A path one step away from the write call (a helper's argument, a loop over file
     names) was not followed, so the edit was invisible.

Exit non-zero on any mismatch.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "gate"))
from parse_tool_result import changed_kinds, is_verification_command  # noqa: E402

CHECKS = []


def heredoc(body):
    return "python - <<'EOF'\n" + body + "\nEOF"


def kinds(command):
    return changed_kinds({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "/w/app"})


# 1. every writing mode is a write, and a script that writes does not verify itself
for call, writes in [
    ('open("src/a.py", "r+b")', True), ('open("src/a.py", "r+")', True), ('open("src/a.py", "rb+")', True),
    ('open("src/a.py", "wt")', True), ('open("src/a.py", "w+b")', True), ('open("src/a.py", mode="r+")', True),
    ('Path("src/a.py").open("w")', True), ('open("src/a.py", "wb")', True),
    ('open("src/a.py", "rb")', False), ('open("src/a.py", "rt")', False), ('open("src/a.py")', False),
    ('Path("src/a.py").open("rb")', False), ('Path("src/a.py").open()', False),
]:
    command = heredoc(f"from pathlib import Path\nf = {call}\nassert f")
    CHECKS.append((f"writes? {call}", kinds(command), ["code"] if writes else []))
    CHECKS.append((f"verifies? {call}", is_verification_command(command), not writes))

# 2. a literal one step away from the write call
for label, body, want in [
    ("helper", 'def w(p, s):\n  open(p, "w").write(s)\nw("src/a.py", "")', ["code"]),
    ("helper, keyword", 'def w(p, s):\n  open(p, "w").write(s)\nw(s="", p="src/a.py")', ["code"]),
    ("helper calls helper", 'def a(p):\n  open(p, "w")\ndef b(q):\n  a(q)\nb("src/a.py")', ["code"]),
    ("helper beside a literal write",
     'def w(p):\n  open("log.md", "w"); open(p, "w")\nw("src/a.py")', ["code", "docs"]),
    ("Path helper", 'from pathlib import Path\ndef w(p):\n  Path(p).write_text("")\nw("src/a.py")', ["code"]),
    ("name in a helper", 'from pathlib import Path\ndef w(n):\n  p = Path(n)\n  p.write_text("")\nw("src/a.py")', ["code"]),
    ("loop", 'for f in ["src/a.py", "b.json"]:\n  open(f, "w")', ["code", "config"]),
    ("loop over a named list", 'E = [("src/a.py", "x")]\nfor p, s in E:\n  open(p, "w").write(s)', ["code"]),
    ("loop over a dict", 'for p, s in {"src/a.py": "x"}.items():\n  open(p, "w").write(s)', ["code"]),
    ("dict keys", 'D = {"src/a.py": "x"}\nfor p in D:\n  open(p, "w").write(D[p])', ["code"]),
    ("loop in a helper", 'def w(p):\n  open(p, "w")\nfor f in ("src/a.py",):\n  w(f)', ["code"]),
    ("a list handed to a helper", 'def w(fs):\n  for f in fs:\n    open(f, "w")\nw(["src/a.py"])', ["code"]),
    ("method", 'class E:\n  def w(self, p, s):\n    open(p, "w").write(s)\nE().w("src/a.py", "b.md")', ["code"]),
    ("static method", 'class E:\n  @staticmethod\n  def w(p):\n    open(p, "w")\nE.w("src/a.py")', ["code"]),
    ("keyword-only", 'def w(*, p):\n  open(p, "w")\nw(p="src/a.py")', ["code"]),
    ("positional-only", 'def w(p, /, s):\n  open(p, "w").write(s)\nw("src/a.py", "")', ["code"]),
    # not a project change
    ("scratch helper", 'def w(p):\n  open(p, "w")\nw("/tmp/a.py")', []),
    ("only read in the loop", 'for f in ["src/a.py"]:\n  s = open(f).read()\nopen("/tmp/o.txt", "w").write(s)', []),
    ("same name in another function",
     'def r(p):\n  return open(p).read()\ndef w(p):\n  open(p, "w")\nr("src/a.py")\nw("/tmp/a.py")', []),
    ("a parameter hides the module's name",
     'n = "src/a.py"\np = n\nopen(p).read()\ndef w(p):\n  open(p, "w")\nw("/tmp/a.py")', []),
    ("... in a loop too",
     'fs = ["src/a.py"]\nfor f in fs: open(f).read()\ndef w(fs):\n  for f in fs:\n    open(f, "w")\nw(["/tmp/a.py"])', []),
    ("a method of the same name is another function",
     'def write(p):\n  open(p, "w")\nwrite("/tmp/a.py")\nlog.write("src/a.py")', []),
    ("helper never called", 'def w(p):\n  open(p, "w")\nprint("src/a.py")', []),
    ("temp dir built by the program",
     'import os, tempfile\nd = tempfile.mkdtemp()\ndef w(p):\n  open(p, "w")\nw(os.path.join(d, "a.py"))', []),
    # never an exception
    ("recursive helper", 'def w(p):\n  open(p, "w")\n  w(p)\nw("src/a.py")', ["code"]),
    ("self assignment", 'p = p\nopen(p, "w")', []),
    ("not Python 3", 'print "x"\nfor f in ["src/a.py"]: open(f, "w")', ["code"]),
]:
    if label == "not Python 3":
        want = kinds(heredoc(body))  # only: no crash
    CHECKS.append((label, kinds(heredoc(body)), want))

t = time.time()
kinds(heredoc("\n".join(f'def w{i}(p):\n  open(p, "w")\nw{i}("src/a{i}.py")' for i in range(400))))
CHECKS.append(("400 helpers stay fast", time.time() - t < 3, True))


def main():
    bad = 0
    for label, got, want in CHECKS:
        ok = got == want
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} got={got!r} want={want!r} {label}")
    print("-" * 78)
    print(f"RESULT: {bad}/{len(CHECKS)} mismatched." if bad else f"RESULT: all {len(CHECKS)} checks match.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())


def test_script():
    """pytest entry."""
    assert main() == 0
