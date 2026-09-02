"""The contract between anything that answers questions and anything that scores them.

Lives at the top level rather than under `agent/` because it is the interface
*between* packages: `eval/` scores it, `agent/` produces it, `api/` serialises it.
Putting it under `agent/` would make the scorer depend on the thing it scores.

The central decision recorded here: **the model that drafts an answer declares its
numeric claims as structured data.** Nothing downstream parses numbers out of prose.

The spec (M3) calls the hallucinated-number rate "an exact count, not a judgment
call". That is only true if the numbers are data. Trying to recover them from a
sentence like

    "In Season 3, 2 sharks invested Rs 1.5 crore for 5% equity, valuing it at
     Rs 30 crore."

means deciding whether `1.5` is one number or two, that `crore` means the database's
`lakhs` column times 100, and that `5%` is an equity percentage rather than a count
of sharks. Every bug in that logic silently corrupts the project's headline metric.

Declaration has one hole: a model could state a number in the prose and not declare
it, leaving it unverified. `undeclared_numbers()` below closes it. Note what that
function has to do — merely *notice* that a digit exists, not interpret it. That is
a job a regex is actually good at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol, runtime_checkable


class Unit(StrEnum):
    """Units a claim can be expressed in.

    A closed set, so a typo is a type error rather than a silently unverifiable
    claim. Money is always LAKHS — the spec stores every amount in lakhs, so
    normalisation happens at declaration time, not at comparison time.
    """

    LAKHS = "lakhs"
    PCT = "pct"
    COUNT = "count"
    YEAR = "year"
    SEASON = "season"
    EPISODE = "episode"


class RefusalReason(StrEnum):
    """Why an answer was withheld.

    Refusal is a tracked outcome, not a failure (spec principle 5), so the reason
    is data the eval report groups by — "how often do we refuse for lack of
    evidence" is a different question from "how often does verification fail".
    """

    NO_EVIDENCE = "no_evidence"
    VERIFICATION_FAILED = "verification_failed"
    UNDECLARED_NUMBER = "undeclared_number"
    OUT_OF_SCOPE = "out_of_scope"
    NOT_IMPLEMENTED = "not_implemented"


@dataclass(frozen=True, slots=True)
class NumericClaim:
    """One checkable numeric assertion, declared by the model that wrote the answer.

    `value` is normalised; `surface` is how it was actually written in the prose.
    Both are needed: the verifier compares `value` against an independently derived
    figure, while `undeclared_numbers()` uses `surface` to confirm the prose contains
    no digits the model failed to declare. Without `surface`, "Rs 1.5 crore" in the
    text could never be matched to `value=150`.

    Deliberately carries no SQL. The M3 verifier derives its own query from
    `description`; letting the drafting model supply the check would make the
    verification circular rather than independent.
    """

    value: Decimal
    unit: Unit
    surface: str
    description: str

    def __post_init__(self) -> None:
        if not self.surface.strip():
            raise ValueError("NumericClaim.surface must be non-empty")
        if not self.description.strip():
            raise ValueError("NumericClaim.description must be non-empty")


@dataclass(frozen=True, slots=True)
class Citation:
    """Where a piece of the answer came from."""

    path: str
    reference: str
    # None for exact paths (SQL, graph) which either match or don't. Populated for
    # the vector path, where it feeds the M4 calibrator as a feature.
    score: float | None = None


# Digit runs, including decimals and thousands separators: 5, 1.5, 1,200, 30.
_NUMBER_IN_PROSE = re.compile(r"\d+(?:[.,]\d+)*")


@dataclass(frozen=True, slots=True)
class Answer:
    """What every agent returns.

    Frozen because an Answer flows through verify -> decide, and each node should
    return a new one rather than mutate in place. That keeps the trace meaningful:
    every state is a value you can log and compare.
    """

    question: str
    text: str
    claims: tuple[NumericClaim, ...] = ()
    citations: tuple[Citation, ...] = ()
    refused: bool = False
    refusal_reason: RefusalReason | None = None
    # None until a fitted calibrator exists (spec principle 4: confidence is
    # measured, never asserted). Typed Optional so strict mypy forces every
    # reader to handle its absence instead of defaulting to a made-up number.
    confidence: float | None = None

    def __post_init__(self) -> None:
        """Reject nonsensical combinations at construction.

        Any Answer that exists is valid, so downstream code needs no defensive
        checks. Cheaper to enforce once here than to re-check at every use site.
        """
        if self.refused:
            if self.refusal_reason is None:
                raise ValueError("a refusal must carry a refusal_reason")
            if self.claims:
                raise ValueError("a refusal cannot make numeric claims")
        elif self.refusal_reason is not None:
            raise ValueError("refusal_reason set on an answer that was not refused")

        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"confidence must be in [0, 1], got {self.confidence}")


def undeclared_numbers(answer: Answer) -> tuple[str, ...]:
    """Digit runs present in the prose that no declared claim accounts for.

    The safety net under the declaration design. A non-empty result means the model
    stated a number it never committed to — which is therefore unverified — and the
    M3 decide node should refuse with RefusalReason.UNDECLARED_NUMBER.

    Note the modest job: detect that a number exists, not interpret it. Comparison
    is on the raw token, so "Rs 1.5 crore" in the text matches a claim whose surface
    is "Rs 1.5 crore" regardless of the normalised value being 150.

    Open policy question, deliberately deferred to M3 when there is real data to
    look at: is "Season 3" a claim that must be declared, or context that should be
    exempt? Today the rule is strict — every digit must be declared — because it is
    easier to relax a rule than to discover you needed one.
    """
    declared: set[str] = set()
    for claim in answer.claims:
        declared.update(_NUMBER_IN_PROSE.findall(claim.surface))
    return tuple(n for n in _NUMBER_IN_PROSE.findall(answer.text) if n not in declared)


@runtime_checkable
class Agent(Protocol):
    """Anything the eval harness can score.

    A Protocol (structural) rather than an ABC (nominal), so implementations need
    not import or subclass anything. The dependency points one way: the harness
    knows this shape, and nothing has to know about the harness.

    Synchronous for now. M3 may want async so the eval runner can fan out across
    questions; that is a real decision with a real cost, and making everything
    async today would be scaffolding for a milestone we have not reached.
    """

    name: str

    def answer(self, question: str) -> Answer: ...
