#!/usr/bin/env python3
"""A path held in a shell variable is judged by every value the variable is given.

Scratch files reached through `T=$(mktemp)`, `S=$(cygpath "$TEMP")/x`, a variable
built from another, `Join-Path` or a loop were counted as project changes. The other
half is the false pass: the last assignment won, so `X=src/a.py; echo > $X; X=/tmp/b`
was no change.

Exit non-zero on any mismatch.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "gate"))
from parse_tool_result import changed_kinds, shell_written_paths  # noqa: E402

CHECKS = []


def kinds(command, tool="Bash"):
    return changed_kinds({"tool_name": tool, "tool_input": {"command": command}, "cwd": "D:/work/app"})


for command, want in [
    # scratch
    ("T=$(mktemp); git show HEAD:src/a.py > $T; wc -l $T", []),
    ('T="$(mktemp -d)"; echo x > "$T/a.py"', []),
    ("T=$(mktemp -d /tmp/x.XXXX); echo x > $T/a.py", []),
    ("S=/tmp/work; X=$S/out; echo x > $X/a.json", []),
    ('S=$(cygpath "$TEMP")/work; echo x > $S/a.json', []),
    ('S="$(cygpath -u "$TEMP")/work"; echo x > "$S/a.json"', []),
    ("cd /tmp/work; for f in a.json b.json; do echo x > $f; done", []),
    ("for f in /tmp/a.py /tmp/b.py; do echo x > $f; done", []),
    ("P=/tmp/a; P=$P/b; echo x > $P/c.py", []),
    ("T=$(mktemp -d); cd $T; echo x > a.py", []),
    # the project
    ("D=src; echo x > $D/a.py", ["code"]),
    ("P=$(git ls-files | head -1); echo x > $P", ["other"]),
    ("X=src/a.py; echo 1 > $X; X=/tmp/b", ["code"]),
    ("X=src/a.py; echo 1 > $X; X=$(mktemp)", ["code"]),
    ("TEMPLATE=$(git ls-files | head -1); echo x > $TEMPLATE", ["other"]),
    ('OUT="$(cat /tmp/p)/src/a.py"; echo x > "$OUT"', ["code"]),
    ("OUT=$(cat /tmp/p)/src/a.py; echo x > $OUT", ["code"]),
    ("OUT=`cat /tmp/p`/src/a.py; echo x > $OUT", ["code"]),
    ("T=$(mktemp -p src); echo x > $T", ["other"]),
    ("T=$(mktemp ./x.XXXX); echo x > $T", ["other"]),
    ("T=$(mktemp -d); echo x > $T/a.py; cp $T/a.py src/a.py", ["code"]),
    ("S=/tmp/w; for f in $S/a.py src/b.py; do echo x > $f; done", ["code"]),
    ("cd /tmp/w; for f in a.py D:/work/app/b.py; do echo x > $f; done", ["code"]),
    ("cd /tmp/w; for f in $(git ls-files); do echo x > $f; done", ["other"]),
    ("for f in a.md src/b.py; do sed -i s/a/b/ $f; done", ["code", "docs"]),
    ("cd /tmp/w; for d in /d/work/app/src; do cd $d; echo x > a.py; done", ["code"]),
    ("cd /tmp/w; for d in /tmp/w /d/work/app/src; do cd $d; echo x > a.py; done", ["code"]),
    ('L="/tmp/a.py src/b.py"; for f in $L; do echo x > $f; done', ["code"]),
    ('L="/tmp/a.py /tmp/b.py"; for f in $L; do echo x > $f; done', []),
    ('L="/tmp/a b.py"; for f in "$L"; do echo x > "$f"; done', []),
    ('for f in "/tmp/a b.py"; do echo x > "$f"; done', []),
    ("for f in '/tmp/a b.py' /tmp/c.py; do echo x > \"$f\"; done", []),
    ('for f in "/tmp/a b.py" src/c.py; do echo x > "$f"; done', ["code"]),
    ('for f in "src/a b.py"; do echo x > "$f"; done', ["code"]),
    ('for f in "$TEMP"/a.py src/"b".py; do echo x > "$f"; done', ["code"]),
    ('T=/tmp/x; for f in "$T"/a.py "$T/b c.py"; do echo x > "$f"; done', []),
    # a $( … ) inside the cd's own argument does not undo that cd
    ("cd /tmp/x && cd D:/work/app/$(echo src) && rm a.py", ["code"]),
    ("cd /tmp/x && cd D:/work/app/$(basename $(pwd)) && rm a.py", ["code"]),
    ("cd D:/work/app && cd /tmp/x/$(echo d) && rm a.py", []),
    ("(cd /tmp/x/$(echo d) && ls); rm src/a.py", ["code"]),
    ("cd /tmp/x/$((1+1)) && rm a.py", []),
    ("cd /tmp/x/$(((1+1)*2)) && rm a.py", []),
    ("cd /tmp/x && cd D:/work/app/$((1+1)) && rm a.py", ["code"]),
    ("(cd /tmp/x/$((1+1))) && rm src/a.py", ["code"]),
    ("cd /tmp/x/$((2*(1+1))) && rm a.py", []),
    ("((cd /tmp/x) && rm src/a.py)", ["code"]),
    # the same without a variable
    ("cd $(mktemp -d); echo x > a.py", []),
    ('cd "$(mktemp -d)" && echo x > a.py && rm b.py', []),
    ("cd $(mktemp -d /tmp/x.XXXX) && echo x > a.py", []),
    ('echo x > "$(mktemp -d)/a.py"', []),
    ("cd $(mktemp -d) && ls; cd D:/work/app; echo x > a.py", ["code"]),
    ("(cd $(mktemp -d) && ls); echo x > src/a.py", ["code"]),
    ("cd $(mktemp -d -p src); echo x > a.py", ["code"]),
    ("cd $(git rev-parse --show-toplevel); echo x > a.py", ["code"]),
    # a cd inside ( … ) or $( … ) ends with it
    ("(cd /tmp/x && ls); echo x > src/a.py", ["code"]),
    ("(cd /tmp/x; ls)\necho x > src/a.py", ["code"]),
    ("T=$(mktemp -d); (cd $T; ls); echo x > src/a.py", ["code"]),
    ("D=$(cd /tmp/x; pwd); echo x > src/a.py", ["code"]),
    ('D="$(cd /tmp/x; pwd)"; python - <<\'E\'\nopen("src/a.py", "w")\nE', ["code"]),
    ("(cd /tmp/x && ls); rm src/a.py", ["code"]),
    ("(cd /tmp/x && ls); python - <<'E'\nopen('src/a.py', 'w')\nE", ["code"]),
    ("(cd /tmp/x && ls) > src/a.py", ["code"]),
    ("(cd /tmp/x); python - <<'E'\nopen('src/a.py', 'w')\nE", ["code"]),
    ("(cd /tmp/x); echo x > src/a.py; rm src/b.md", ["code", "docs"]),
    ("sed -i '' s/a/b/ src/a.py", ["code", "other"]),  # the BSD form, read as before
    ("LOG=/tmp/build-$(date +%s).txt; make > $LOG", []),
    ("LOG=/tmp/build-`date +%s`.txt; make > $LOG", []),
    ("LOG=out/build-$(date +%s).txt; make > $LOG", ["docs"]),
    ("(cd /tmp/x && echo x > a.py)", []),
    ("(cd /tmp/x && (ls); echo x > a.py; rm b.py)", []),
    ("cd /tmp/x; (cd D:/work/app; ls); echo x > a.py; rm b.py", []),
    ("for f in src/a.py; do rm $f; done", ["code"]),
    ("for f in a b\ndo\n  rm src/$f.py\ndone", ["code"]),
    ("for f in src/a.py; do cat $f; done", []),
    ("for d in src lib; do cd $d; echo x > a.py; done", ["code"]),
]:
    CHECKS.append((command, kinds(command), want))

for command, want in [
    ('$f = Join-Path $env:TEMP "a.cmd"; Set-Content $f "x"', []),
    ('$f = (Join-Path -Path $env:TEMP -ChildPath a.ps1); Set-Content $f "x"', []),
    ("$p = Join-Path $env:TEMP a; $q = Join-Path $p b.ps1; Set-Content $q x", []),
    ('$p = Join-Path $PSScriptRoot "a.py"; Set-Content $p x', ["code"]),
    ('$p = Join-Path (Get-Location) "tmp\\a.ps1"; Set-Content $p x', ["other"]),
    ("Set-Content (Join-Path $env:TEMP a.py) x", []),
    ('Set-Content -Path (Join-Path $env:TEMP "a b.py") -Value x', []),
    ("Set-Content (Join-Path (Join-Path $env:TEMP d) a.py) x", []),
    ("'x' | Out-File (Join-Path $env:TEMP a.py)", []),
    ("Set-Content (Join-Path $PSScriptRoot a.py) x", ["code"]),
    ("Set-Content (Join-Path src a.py) x", ["code"]),
    ("Copy-Item (Join-Path $env:TEMP a.py) src\\a.py", ["code"]),
    ('$p = "src\\a.py"; [IO.File]::WriteAllText($p, "x")', ["code"]),
    ('$p = Join-Path $env:TEMP a.ps1; [IO.File]::WriteAllText($p, "x")', []),
]:
    CHECKS.append((command, kinds(command, "PowerShell"), want))

# Read directly: `kinds` also has mutated_paths, which would hide a miss here.
for empty in ("''", '""'):
    CHECKS.append((f"sed -i {empty}: the file after an empty argument is still seen",
                   "src/a.py" in shell_written_paths(f"sed -i {empty} s/a/b/ src/a.py", "D:/work/app"), True))

t = time.time()
kinds("; ".join(f"A{i}=$A{i - 1}$A{i - 1}; A{i}=x" for i in range(1, 60)) + "; echo x > $A59")
kinds("A=$(" * 1000 + "; echo x > $A")
kinds("X=" + "a" * 30000 + "; echo x > $X")
CHECKS.append(("no blow-up on chained or unclosed values", time.time() - t < 5, True))


def main():
    bad = 0
    for label, got, want in CHECKS:
        ok = got == want
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} got={got!r} want={want!r} {label[:110]}")
    print("-" * 78)
    print(f"RESULT: {bad}/{len(CHECKS)} mismatched." if bad else f"RESULT: all {len(CHECKS)} checks match.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())


def test_script():
    """pytest entry."""
    assert main() == 0
