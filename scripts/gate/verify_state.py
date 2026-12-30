#!/usr/bin/env python3
"""Stop-time decision for the fablize observation gate.

The decision is made purely from observed ledger state — never from the
assistant's claim text — so it is language-agnostic. Deep-only: it blocks a
DEEP, non-docs task that changed files but has no OBSERVED successful
verification. This catches "I changed code and tests pass" when no test was
ever run, or ran and failed. Normal mode no longer hard-blocks (deep-only —
measured noise with no proven benefit). Complementary to finish-the-work.sh
(which catches promise-no-act).
"""

from __future__ import annotations

from typing import Any


MAX_STOP_BLOCKS = 2


def has_successful_verification(ledger: dict[str, Any]) -> bool:
    """A verification ran and nothing observed says it failed.

    `success` is tri-state, and the third state is the common one. True is an
    observed pass; False is an observed failure; None means the command ran, was
    recognised as a verification, and its output carried no status-shaped signal
    for `exit_success()` to read. Measured across 3,347 real ledgers: of 136
    recorded verifications, 97 are None, 25 True, 14 False. **Seventy-one percent.**

    Requiring `is True` therefore told the model it had skipped verification for
    most checks that actually ran and passed — `check_doc: ERROR 0 / WARN 0` is
    matched by neither FAILURE_RE nor SUCCESS_RE, and the hook payload usually
    carries no exit code to short-circuit the text inference.

    That is the same mistake as the false positives fixed in 2.1.5: asserting
    something about evidence never seen. None is not proof of a pass, but it is
    not grounds to claim nothing was verified either. An observed failure still
    does not satisfy the gate — a turn whose only check returned False blocks,
    and the failure is disclosed separately through the ledger's `failures`.

    The LATEST result decides, not any of them. With PostToolUseFailure wired,
    a later failing run is finally visible; letting an earlier pass outvote it
    meant "pytest passed, edit, pytest failed, stop" went through.

    A non-docs change AFTER that result also voids it: "pytest passed, then
    a - b became a + b, stop" went through on a check of code that no longer
    exists. gate_post_tool sets `unverified_change` on every non-docs change and
    clears it on every non-failing verification.
    """
    results = ledger.get("verification_results", [])
    if ledger.get("unverified_change"):
        return False
    return bool(results) and results[-1].get("success") is not False


def docs_only(ledger: dict[str, Any]) -> bool:
    kinds = set(ledger.get("change_kinds", []))
    return bool(ledger.get("changed_files_seen")) and bool(kinds) and kinds <= {"docs"}


def should_block_stop(ledger: dict[str, Any]) -> tuple[bool, str]:
    block, reason = _gap(ledger)
    # The user forbade running checks this turn: warn (warning_after_max_blocks),
    # never push the model to run what the user just ruled out.
    if block and ledger.get("verify_forbidden") is True:
        return False, ""
    return block, reason


# The fixed head of the "voided check" reason. gate_stop logs this, not the full
# reason, to the holdout events: the rest names project paths.
VOIDED_REASON = "fablize gate: a change was recorded after the last check"
# The reason's last clause. A host that runs the stop hook once (Kiro v3) swaps it
# out (hooks/kiro.py), so the model is not told "twice" and "once" together.
REPEAT_NOTE = "this reminder repeats at most twice, then the turn ends with an unverified warning to the user."


def _gap(ledger: dict[str, Any]) -> tuple[bool, str]:
    mode = ledger.get("task_mode") or "quick"
    stop_blocks = int(ledger.get("stop_blocks") or 0)
    changed = bool(ledger.get("changed_files_seen"))
    verified = has_successful_verification(ledger)

    if stop_blocks >= MAX_STOP_BLOCKS:
        return False, ""
    if mode == "quick":
        return False, ""
    if docs_only(ledger):
        return False, ""
    # Block only when a DEEP turn actually changed something and ran no observed
    # verification. A deep turn that changed nothing (analysis/planning/reading)
    # has nothing to verify, so it is NOT blocked — the old "add observable proof"
    # nag was a false-positive on ~1/3 of deep firings (docs/MEASUREMENT_PROTOCOL.md).
    if mode == "deep" and changed and not verified:
        # The old text offered "or, if none applies, say so" as a way out; saying so
        # never released the gate, only the 2-reminder cap did.
        # The user's ban outranks the gate even when the prompt matcher missed it
        # ("테스트 돌릴 필요 없어"): the model may answer the block by saying so.
        tail = ("If none can run, or the user said not to run tests/commands, do not run them; "
                "say so in the final response — " + REPEAT_NOTE)
        results = ledger.get("verification_results") or []
        if results and results[-1].get("success") is not False and ledger.get("last_change"):
            # A passing check was voided by a later change. Saying which one and how
            # to settle it: a verified turn told only "run a check" re-ran the same
            # tests with no idea why (observed: an e2e fixture written next to the
            # repo after pytest, then an e2e script the gate could not see).
            # "the last check", not "passing": success None (no status seen) also lands here.
            # "a change was recorded", not "files changed": a failed shell write is
            # still counted (as on main) though it may have changed nothing.
            # Temp forms named are only ones is_scratch accepts AND that resolve: not
            # %TEMP% (expanded by neither tool), not $TEMP (unset in Bash on
            # Linux/macOS, so `$TEMP/x` would write to /x).
            # Only literal forms: `Join-Path $env:TEMP ...` counts only when assigned to a
            # variable first, `${env:TEMP}` is not recognised, and in PowerShell `/tmp/` is the drive root, not temp.
            # "counts too", said first: Kiro E2E (2026-11-03), 3 of 4 runs read the old
            # "if a write is not part of this project ... those do not count" as "a
            # fixture outside the project does not count" and stopped on that claim.
            return True, (f"{VOIDED_REASON} (latest: "
                          f"`{ledger['last_change']}`); a write outside this project counts too, "
                          "unless it is in a temp folder. "
                          "Re-run the narrowest check that covers it, or, if a check you wrote "
                          "verifies it, run that check as check_<what> or verify_<what> "
                          "(.py/.sh/.ps1) so the gate sees it. Keep fixture and scratch files in "
                          "your session scratchpad or under a path that begins literally with /tmp/ "
                          "in Bash or $env:TEMP\\ in PowerShell: writes there are not counted. " + tail)
        # How a check is SEEN, said on the first block too. Observed 2026-11-06: told only
        # "run a verification command", the model re-ran the same ad-hoc checks (a pipe
        # into the changed hook, `python -c "json.load(...)"`, the changed command
        # itself) twice; none was recognised, so a verified turn hit the cap.
        return True, ("fablize gate: run the narrowest verification command for the changed behavior "
                      "before the final response. The gate counts a test runner (pytest, npm test, ...) "
                      "or a script named check_<what> / verify_<what> (.py/.sh/.ps1); an ad-hoc command "
                      "(running the changed thing, piping into it, `python -c` without assert) is not "
                      "seen, so put such a check in a check_<what> script and run that. " + tail)
    # deep-only: normal mode no longer hard-blocks; it keeps an advisory prompt nudge.
    return False, ""


# Shown to the USER (Stop systemMessage): by now the model's turn is over, so an
# instruction to "include it in the final report" would reach no one.
GAP_WARNING = ("fablize gate: files changed this turn but no successful verification was "
               "observed — treat the result as unverified.")


def warning_after_max_blocks(ledger: dict[str, Any]) -> str:
    if int(ledger.get("stop_blocks") or 0) >= MAX_STOP_BLOCKS and not has_successful_verification(ledger):
        return GAP_WARNING
    if ledger.get("verify_forbidden") is True and _gap(ledger)[0]:
        return GAP_WARNING
    return ""
