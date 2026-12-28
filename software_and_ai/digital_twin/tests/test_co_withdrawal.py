"""The withdrawn carbon-monoxide instruction must not come back.

SAFETY.md section 2 withdraws the home build of the Ag/WO3 step, and withdraws
the instruction this project used to give with it: "You MUST have an active
residential CO detector placed directly next to the bioreactor". The reasoning
is in SAFETY.md -- a detector is necessary and not sufficient, because it is the
right instrument for a process that might leak and not a control for a process
whose purpose is to generate the gas continuously.

That withdrawal was published in SAFETY.md and then sat there for weeks while
README.md went on giving the old instruction, four lines under its own link to
SAFETY.md, and CONTRIBUTING.md went on paying a bounty for making the CO step
more efficient "using garage-accessible chemicals". A reader who starts at the
README -- which is every reader arriving from GitHub -- got the withdrawn advice
and never saw the withdrawal. These checks exist so that cannot happen twice.

The hard part is that this project must stay ABLE TO SAY WHAT WAS WRONG. A check
that simply bans the string "CO detector" would fail SAFETY.md itself, which
quotes the old instruction in order to reject it, and would push the project
towards quietly deleting its own history instead of marking it. So the checks
below match the INSTRUCTION -- an obligation aimed at the reader -- and allow the
same words inside a quotation or next to a withdrawal marker.
"""
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]

#: Every .md file in the repository, excluding vendored or generated trees.
def _markdown_files():
    skip = {".git", "node_modules", ".venv", "venv", "__pycache__"}
    return sorted(
        p for p in REPO_ROOT.rglob("*.md")
        if not any(part in skip for part in p.parts)
    )


#: Words that mark a passage as describing the withdrawal rather than issuing
#: the instruction. "used to" and "previous" cover the historical framing;
#: "necessary and not sufficient" is SAFETY.md's own verdict.
WITHDRAWAL_MARKERS = (
    "withdraw",
    "used to read",
    "used to require",
    "previous instruction",
    "necessary and not sufficient",
    "necessary and is not sufficient",
    "do not build or operate",
)

#: A detector mention: the device, however spelled.
DETECTOR = re.compile(
    r"\b(?:residential|domestic|household)?\s*(?:CO|carbon\s+monoxide)\s+"
    r"(?:detector|alarm|monitor)s?\b",
    re.IGNORECASE,
)

#: An obligation aimed at the reader, within the same sentence as the device.
#: This is what distinguishes "use a CO detector" (an instruction) from
#: "a detector is necessary and not sufficient" (an assessment).
OBLIGATION = re.compile(
    r"\b(?:you\s+must|must\s+have|must\s+install|ensure(?:\s+\w+){0,3}\s*,?\s*use|"
    r"use\s+an?|install\s+an?|fit\s+an?|place\s+an?|equip\s+with|"
    r"requires?\s+an?|mandatory)\b",
    re.IGNORECASE,
)


def _sentences(text):
    """Split on sentence enders and list-item boundaries, keeping offsets."""
    for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
        s = m.group(0).strip()
        if s:
            yield s


def _offending_sentences(text):
    """Sentences that instruct the reader to rely on a CO detector.

    A sentence is allowed if it carries a withdrawal marker, or if the device
    mention sits inside a quotation -- the form SAFETY.md uses to quote the old
    instruction verbatim in order to reject it.
    """
    out = []
    for sentence in _sentences(text):
        if not DETECTOR.search(sentence):
            continue
        low = sentence.lower()
        if any(marker in low for marker in WITHDRAWAL_MARKERS):
            continue
        # Quoted verbatim: the straight and curly double quote, and markdown
        # strikethrough, all mean "this is being shown, not said".
        if re.search(r'["\u201c\u201d].{0,200}?(?:CO|carbon\s+monoxide)\s+'
                     r'(?:detector|alarm|monitor)', sentence, re.IGNORECASE):
            continue
        if "~~" in sentence:
            continue
        if OBLIGATION.search(sentence):
            out.append(sentence)
    return out


@pytest.mark.parametrize("path", _markdown_files(), ids=lambda p: str(p.name))
def test_no_live_co_detector_instruction(path):
    """No document may tell a builder to rely on a CO detector."""
    offenders = _offending_sentences(path.read_text(encoding="utf-8"))
    assert not offenders, (
        f"{path.relative_to(REPO_ROOT)} instructs the reader to rely on a CO "
        f"detector. SAFETY.md section 2 withdrew that instruction: a detector is "
        f"necessary and not sufficient. Quote the withdrawal, do not reissue the "
        f"instruction.\nOffending text:\n  " + "\n  ".join(offenders)
    )


def test_the_check_can_still_describe_the_withdrawal():
    """The guard must not forbid SAFETY.md from quoting what it withdrew.

    This is the failure mode that makes string bans useless: the moment a
    project cannot state the instruction it retracted, the retraction stops
    being legible and the next contributor reinvents the instruction.
    """
    safety = (REPO_ROOT / "SAFETY.md").read_text(encoding="utf-8")
    assert "CO detector" in safety, "SAFETY.md should still quote the old instruction"
    assert not _offending_sentences(safety), (
        "the guard is over-matching: it flags SAFETY.md's own account of the "
        "withdrawal, which must stay allowed"
    )


#: Documents that describe the CO-generating step at all must point at the
#: withdrawal, so a reader cannot meet the chemistry without meeting the verdict.
CO_SUBJECT = re.compile(r"carbon\s+monoxide|solar-to-CO", re.IGNORECASE)


@pytest.mark.parametrize("path", _markdown_files(), ids=lambda p: str(p.name))
def test_co_documents_carry_the_withdrawal(path):
    text = path.read_text(encoding="utf-8")
    if not CO_SUBJECT.search(text):
        pytest.skip("does not describe the CO step")
    low = text.lower()
    assert any(m in low for m in WITHDRAWAL_MARKERS), (
        f"{path.relative_to(REPO_ROOT)} describes the carbon-monoxide step "
        f"without any reference to its withdrawal. SAFETY.md section 2 says "
        f"'Do not build or operate it.' A document that describes the build "
        f"must say so too, or link SAFETY.md."
    )


def test_no_bounty_for_improving_the_co_step():
    """We must not pay people to make a withdrawn build work better."""
    for path in _markdown_files():
        # The line, not the sentence, is the unit here: a withdrawn bounty is a
        # markdown bullet, and its strikethrough and its "withdrawn" note sit in
        # a different sentence from the solicitation they retract.
        for line in path.read_text(encoding="utf-8").split("\n"):
            if not re.search(r"solar-to-CO", line, re.IGNORECASE):
                continue
            low = line.lower()
            if "~~" in low or any(m in low for m in WITHDRAWAL_MARKERS):
                continue
            if re.search(r"\b(?:increase|improve|optimi[sz]e|maximi[sz]e)\b", low):
                pytest.fail(
                    f"{path.relative_to(REPO_ROOT)} solicits work on the "
                    f"efficiency of a withdrawn build:\n  {line.strip()}"
                )
