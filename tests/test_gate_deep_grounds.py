#!/usr/bin/env python3
"""A word is a ground for deep mode only where the user asks for something.

`deep` arms the blocking Stop gate, and it used to fire on a topic word anywhere:
inside a path, in the name of a department, in pasted output. The second half holds
the other side: real work must stay deep, including the near misses of each rule.

Exit non-zero on any mismatch.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "gate"))

from classify_task import classify_prompt, signals  # noqa: E402

PASTE = '<pasted_content id="a1">\n%s\n</pasted_content id="a1">'
CHECKS = []


def check(label, got, want):
    CHECKS.append((label, got, want))


# Not a ground: (prompt, mode, risks)
for prompt, mode, risks in [
    # path and file names
    ("C:\\repo\\app-deploy\\ 폴더로 옮기고 README 수정해줘", "normal", []),
    ("~/lab/deploy/web/.env 값을 수정해줘", "normal", []),
    ("fix the typo in /srv/deploy/readme.txt", "normal", []),
    ("D:/data/.auth 파일을 열어 줘", "quick", []),
    ("update docs/auth.md", "normal", []),
    ("deploy/ 폴더의 오타를 수정해줘", "normal", []),
    ("~/lab/deploy/에 있는 오타를 수정해줘", "normal", []),
    ("edit https://example.com/security/faq", "normal", []),
    ("fix the comment in db/migration/0001.sql", "normal", []),
    # an organisation or product, not the task
    ("보안부서에서 쓴 문서라 여기에는 넣지 말고 README 수정해줘", "normal", []),
    ("보안팀 연락처를 수정해줘", "normal", []),
    ("보안 소프트웨어가 막으니 다른 명령으로 수정해줘", "normal", []),
    ("fix the security team's phone number", "normal", []),
    # pasted output
    ("이 출력에서 오타를 수정해줘\n" + PASTE % "auth parse ok, deploy to production done", "normal", []),
]:
    check(f"not deep {prompt!r}", classify_prompt(prompt), (mode, risks))

# Still a ground
for prompt in [
    "인증 로직 보안 점검해줘",
    "배포해줘",
    "deploy to production",
    "refactor the auth module",
    "보안 취약점 고쳐줘",
    "do a security assessment of the login flow",
    # a path next to the order
    "C:\\repo\\app\\ 를 운영 서버에 배포해줘",
    "deploy ./web/index.html to production",
    "src/login.py 의 인증 로직을 고쳐줘",
    "src/auth/login.py를 리팩터해줘",
    # a slash that means "or", and a slash command
    "배포/릴리즈 해줘",
    "인증/인가 로직 수정해줘",
    "DB/테이블 구조를 수정해줘",
    "개발/production/스테이징 설정을 수정해줘",
    "테이블/DB 구조를 수정해줘",
    "auth/security review",
    "/deploy",
    # a sentence end is not a file extension
    "Fix auth. Then test it",
    # the organisation asks, the work is still named
    "보안팀 요청대로 인증 로직을 고쳐줘",
    "보안 팀즈 알림을 고쳐줘",
    # the order stands outside the paste
    "배포해줘\n" + PASTE % "build ok",
    # the paste is the whole request, or never closed
    PASTE % "deploy to production",
    '<pasted_content id="a1">\nlog line\n배포해줘',
]:
    check(f"deep {prompt!r}", classify_prompt(prompt)[0], "deep")

# Only the deep grounds ignore a paste: a pasted traceback is still a bug to work on.
trace = PASTE % "Traceback (most recent call last): boom"
check("pasted traceback mode", classify_prompt("봐줘\n" + trace)[0], "normal")
check("pasted traceback signal", [n for n, _ in signals("봐줘\n" + trace)], ["investigation"])


def main():
    bad = 0
    for label, got, want in CHECKS:
        ok = got == want
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} got={got} want={want} {label}")
    print("-" * 78)
    print(f"RESULT: {bad}/{len(CHECKS)} mismatched." if bad else f"RESULT: all {len(CHECKS)} checks match.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())


def test_script():
    """pytest entry."""
    assert main() == 0
