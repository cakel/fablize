#!/usr/bin/env python3
"""Small misreads of real tool calls, each with the near miss that must not change.

  1. A failed unittest run, a coloured verdict and a runner that is not installed
     were "unknown", which passes the Stop gate.
  2. `covered=9 errors=0` was read as "9 errors".
  3. `cp a.py docs/` was a docs change (a false pass); `mv notes.md archive/` was not.
  4. `Remove-Item Env:MODE` was a file change.
  5. A build command quoted in a message was a build.

Exit non-zero on any mismatch.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "gate"))
from parse_tool_result import changed_kinds, exit_success, response_text  # noqa: E402

CHECKS = []


def status(command, out):
    resp = {"stdout": out, "stderr": "", "interrupted": False}
    ev = {"hook_event_name": "PostToolUse", "tool_name": "Bash",
          "tool_input": {"command": command}, "tool_response": resp}
    return exit_success(ev, response_text(resp))


def kinds(command, tool="Bash"):
    return changed_kinds({"tool_name": tool, "tool_input": {"command": command}, "cwd": "/w/app"})


UT, PT = "python -m unittest 2>&1 | tail -5", "python -m pytest -q 2>&1 | tail -5"
for command, out, want in [
    (UT, "Ran 3 tests in 0.1s\n\nFAILED (failures=1)", False),
    (UT, "Ran 3 tests in 0.1s\n\nFAILED (skipped=1, errors=2)", False),
    (UT, "before: FAILED (failures=1)\nafter: Ran 3 tests in 0.1s\n\nOK", None),  # the last run decides
    (PT, "\x1b[31m1\x1b[0m\x1b[31m failed\x1b[0m, \x1b[32m3 passed\x1b[0m", False),
    (PT, "/usr/bin/python: No module named pytest", False),
    ("python3 -m pytest -q 2>&1 || python -m pytest -q", "No module named pytest\n12 passed in 1s", True),
    (PT, "12 passed\ncovered=9 errors=0", True),
    (PT, "12 passed\nfiles: 12 errors: 0", True),
    (PT, "12 passed\ncovered=9 errors=4", False),
    (PT, "Validation finished. 3 errors: a.md, b.md", False),
]:
    CHECKS.append((f"status {out!r}", status(command, out), want))

for command, want in [
    ("cp a.py docs/", ["code"]),
    ("mv notes.md archive/", ["docs"]),
    ("mv a.md .", ["docs"]),
    ("cp a.md b.py lib/", ["code", "docs"]),
    ("cp a.py /tmp/", []),
    ("cp -r src docs/", ["docs"]),    # a tree: left as it was
    ("mv v1.2 archive/", ["other"]),  # not a file extension
    ('gh pr create --body "$(cat <<\'EOF\'\n- checked with npm run build\nEOF\n)"', []),
    ('git commit -m "npm run build ok"', []),
    ("cd web && npm run build", ["other"]),
    ('sh -c "npm run build"', ["other"]),
    ('echo "$(npm run build)"', ["other"]),
    ("# don't\nnpm run build\n# it's", ["other"]),
]:
    CHECKS.append((f"kinds {command!r}", kinds(command), want))

for command, want in [
    ("Remove-Item Env:MODE", []),
    ("Remove-Item Env:A,Env:B", []),
    ("Remove-Item function:prompt", []),
    ("Remove-Item Env:A,src\\a.py", ["code"]),
    ("Copy-Item a.py docs\\", ["code"]),
    ("Copy-Item a.py,README.md lib\\", ["code", "docs"]),
    ("Copy-Item -Recurse a docs/", ["docs"]),
]:
    CHECKS.append((f"pwsh {command!r}", kinds(command, "PowerShell"), want))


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
