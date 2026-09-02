"""The null model: an agent that always refuses.

This exists to calibrate the measuring instrument. A harness that scores this
agent above zero on answerable questions is broken — and that is a bug you can
only catch now, while the expected result is known exactly. Later, when a real
agent produces plausible-looking numbers, a miscalibrated harness is invisible.

It is also the floor. Every result for the rest of the project is measured
against it, which is why the spec insists it ships before any agent logic.

Expected scores on a golden set that is `u` fraction unanswerable:

    accuracy on answerable   0.0     it knows nothing
    coverage                 0.0     it attempts nothing
    refusal recall           1.0     it catches every unanswerable question
    refusal precision        u       exactly the unanswerable fraction

That last line is the sharp test. Refusal *recall* of 1.0 is what a system that
does nothing scores — the metric rewards cowardice, so it cannot catch an
arithmetic bug. Refusal *precision* must come out equal to the unanswerable
share of the set, to the decimal. If the set is 30% unanswerable and the harness
prints 0.30, the scoring maths is provably right.
"""

from sti.contracts import Answer, RefusalReason

# Contains no digits, deliberately: any number here would be an undeclared
# number under our own contract, and the baseline should satisfy the contract
# it is a reference implementation of.
_REFUSAL_TEXT = "I don't have enough evidence to answer that."


class AlwaysRefuseAgent:
    """Refuses everything, cites nothing, claims nothing, asserts no confidence.

    Structurally satisfies the `Agent` protocol without importing it — that is
    the point of a Protocol.
    """

    name = "always_refuse"

    def answer(self, question: str) -> Answer:
        return Answer(
            question=question,
            text=_REFUSAL_TEXT,
            refused=True,
            refusal_reason=RefusalReason.NOT_IMPLEMENTED,
            # Not 0.0. There is no calibrator, so there is no confidence —
            # spec principle 4. A hardcoded 0.0 would be an asserted number.
            confidence=None,
        )
