#!/usr/bin/env python3
"""A background-task notification continues the turn; it is not a new user prompt.

gate_prompt.py recognised machine turns by the payload's `source` alone, and live
sessions still classified notifications by the words in an agent's report. That armed
deep on a normal turn, disarmed a deep one with an unverified edit, and injected the
router packs again. These payloads carry no `source`.

Also pins the single UserPromptSubmit hook: router and gate answer in one process.

Exit non-zero on any mismatch.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts" / "gate"))
import classify_task as C  # noqa: E402

CHECKS = []


def check(label, got, want):
    CHECKS.append((label, got, want))


def hook(name, payload, data_dir):
    env = dict(os.environ, FABLIZE_DATA=str(data_dir), PYTHONUTF8="1")
    env.pop("FABLIZE_HOLDOUT", None)
    p = subprocess.run([sys.executable, str(REPO / "hooks" / name)], env=env, capture_output=True,
                       input=json.dumps(dict({"session_id": "S", "cwd": "/w"}, **payload)).encode("utf-8"))
    return json.loads(p.stdout.decode("utf-8") or "{}")


def context(out):
    return (out.get("hookSpecificOutput") or {}).get("additionalContext", "")


NOTE = ("<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n"
        "<result>%s</result>\n</task-notification>")
REMINDER = "\n<system-reminder>check in</system-reminder>"
EDIT = {"tool_name": "Edit", "tool_input": {"file_path": "/w/src/x.py", "old_string": "a", "new_string": "b"}}
REPORT = NOTE % "One test failed. Reviewed the deployment of the whole database; the html chart is broken."


def turn(*steps):
    """Run prompts (str) and tool calls in order: (last prompt's context, blocked at Stop?)."""
    with tempfile.TemporaryDirectory() as d:
        ctx = ""
        for s in steps:
            if isinstance(s, str):
                ctx = context(hook("gate_prompt.py", {"prompt": s}, d))
            else:
                hook("gate_post_tool.py", s, d)
        return ctx, hook("gate_stop.py", {}, d).get("decision") == "block"


ctx, blocked = turn("fix the typo in x.py", REPORT, EDIT)
check("a report's words do not arm a normal turn", blocked, False)
check("the normal turn stays normal", "task mode: normal" in ctx, True)
check("a report's words inject no pack", "[fablize:" in ctx, False)
check("a deep edit stays armed across a notification",
      turn("refactor the parser thoroughly", EDIT, NOTE % "Done.")[1], True)
check("... with a reminder after it",
      turn("refactor the parser thoroughly", EDIT, NOTE % "Done." + REMINDER)[1], True)
check("the user's words after a notification are still a request",
      turn("fix the typo in x.py", NOTE % "Done." + "\nnow refactor the parser thoroughly", EDIT)[1], True)

is_machine = getattr(C, "is_machine_prompt", None)
check("is_machine_prompt exists", callable(is_machine), True)
if is_machine:
    N, U = NOTE % "x" + "\n", "now refactor the parser thoroughly\n"
    for label, text, want in [
        ("one", N, True), ("two", N + N, True), ("with reminder", N + REMINDER, True),
        ("body quoting an opening tag", NOTE % "the <task-notification> wrapper" + REMINDER, True),
        ("quoted tag, then user", NOTE % "the <task-notification> wrapper" + "\n" + U, False),
        ("user between notifications", N + U + N, False),
        ("user between reminders", N + REMINDER + U + REMINDER, False),
        ("user before", U + N, False), ("reminder only", REMINDER, False),
        ("unclosed", "<task-notification>x", False), ("empty", "", False),
    ]:
        check(f"machine prompt: {label}", is_machine({"prompt": text}), want)
    check("machine prompt: by source", is_machine({"prompt": "x", "source": "system"}), True)
    t = time.time()
    is_machine({"prompt": N * 500 + U + "x" * 200000})
    check("many notifications then text: no backtracking", time.time() - t < 2, True)

# The ban matcher was quadratic in an unbroken Hangul run, against a 30 s hook timeout.
t = time.time()
C.forbids_verification("가" * 12000 + " 명령 실행하지 마")
check("ban matcher is linear in a long Hangul run", time.time() - t < 1, True)
t = time.time()
C.forbids_verification("aB3" * 20000 + "= 명령 실행하지 마")
check("... and in a long ASCII run", time.time() - t < 1, True)

# One process per prompt answers for both.
submit = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"]
check("one UserPromptSubmit hook", [h["command"].count("gate_prompt.py") for e in submit for h in e["hooks"]], [1])
TAG = "[fablize:investigation]"
with tempfile.TemporaryDirectory() as d:
    ctx = context(hook("gate_prompt.py", {"prompt": "figure out why login fails"}, d))
    check("router text comes first, once", (ctx.find(TAG), ctx.count(TAG)), (0, 1))
    check("gate text follows", "fablize gate" in ctx, True)
    blocker = Path(d) / "file"  # a file where the data directory should be: state cannot be written
    blocker.write_text("x", encoding="utf-8")
    ctx = context(hook("gate_prompt.py", {"prompt": "figure out why login fails"}, blocker))
    check("a gate that cannot write state keeps the router text", TAG in ctx, True)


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
