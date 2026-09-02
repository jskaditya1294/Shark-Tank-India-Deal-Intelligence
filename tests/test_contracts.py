"""Tests for the agent contract.

Each test pins one rule, so the file doubles as executable documentation of what
an Answer is allowed to be.
"""

from decimal import Decimal

import pytest

from sti.agent.baseline import AlwaysRefuseAgent
from sti.contracts import (
    Agent,
    Answer,
    Citation,
    NumericClaim,
    RefusalReason,
    Unit,
    undeclared_numbers,
)


def _claim(surface: str, value: str = "1", unit: Unit = Unit.COUNT) -> NumericClaim:
    return NumericClaim(
        value=Decimal(value), unit=unit, surface=surface, description="test claim"
    )


# --- Illegal states must be unrepresentable --------------------------------


def test_refusal_requires_a_reason() -> None:
    with pytest.raises(ValueError, match="refusal_reason"):
        Answer(question="q", text="t", refused=True)


def test_refusal_cannot_carry_claims() -> None:
    with pytest.raises(ValueError, match="cannot make numeric claims"):
        Answer(
            question="q",
            text="t",
            claims=(_claim("5"),),
            refused=True,
            refusal_reason=RefusalReason.NO_EVIDENCE,
        )


def test_non_refusal_cannot_carry_a_refusal_reason() -> None:
    with pytest.raises(ValueError, match="not refused"):
        Answer(question="q", text="t", refusal_reason=RefusalReason.NO_EVIDENCE)


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_confidence_outside_zero_to_one_is_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        Answer(question="q", text="t", confidence=bad)


def test_confidence_defaults_to_none_not_a_number() -> None:
    """Principle 4: no hardcoded confidence. Absence is not 0.5."""
    assert Answer(question="q", text="t").confidence is None


def test_claim_requires_surface_and_description() -> None:
    with pytest.raises(ValueError, match="surface"):
        NumericClaim(value=Decimal(1), unit=Unit.COUNT, surface="  ", description="d")
    with pytest.raises(ValueError, match="description"):
        NumericClaim(value=Decimal(1), unit=Unit.COUNT, surface="1", description="")


def test_answer_is_immutable() -> None:
    answer = Answer(question="q", text="t")
    with pytest.raises((AttributeError, TypeError)):
        answer.text = "changed"  # type: ignore[misc]


# --- The undeclared-number guard -------------------------------------------


def test_prose_with_no_numbers_is_clean() -> None:
    answer = Answer(question="q", text="No figures appear in this sentence.")
    assert undeclared_numbers(answer) == ()


def test_declared_numbers_are_accounted_for() -> None:
    answer = Answer(
        question="q",
        text="2 sharks invested Rs 1.5 crore for 5% equity.",
        claims=(
            _claim("2", "2", Unit.COUNT),
            _claim("Rs 1.5 crore", "150", Unit.LAKHS),
            _claim("5%", "5", Unit.PCT),
        ),
    )
    assert undeclared_numbers(answer) == ()


def test_an_undeclared_number_is_caught() -> None:
    """The hole that declaration would otherwise leave open."""
    answer = Answer(
        question="q",
        text="2 sharks invested Rs 1.5 crore for 5% equity.",
        claims=(_claim("2", "2", Unit.COUNT),),
    )
    assert undeclared_numbers(answer) == ("1.5", "5")


def test_surface_matching_survives_unit_conversion() -> None:
    """Why NumericClaim carries `surface` as well as `value`.

    The prose says "1.5 crore"; the normalised value is 150 lakhs. Matching on
    value alone could never connect the two.
    """
    answer = Answer(
        question="q",
        text="The deal was Rs 1.5 crore.",
        claims=(_claim("Rs 1.5 crore", "150", Unit.LAKHS),),
    )
    assert undeclared_numbers(answer) == ()


def test_thousands_separators_are_treated_as_one_number() -> None:
    answer = Answer(question="q", text="Revenue was 1,200 lakhs.", claims=())
    assert undeclared_numbers(answer) == ("1,200",)


# --- The baseline ----------------------------------------------------------


def test_baseline_satisfies_the_agent_protocol() -> None:
    """Structural typing: no inheritance, no registration."""
    agent: Agent = AlwaysRefuseAgent()
    assert isinstance(agent, Agent)


def test_baseline_always_refuses() -> None:
    agent = AlwaysRefuseAgent()
    for question in ["Which shark invested most?", "", "Who won season 5?"]:
        answer = agent.answer(question)
        assert answer.refused is True
        assert answer.refusal_reason is RefusalReason.NOT_IMPLEMENTED
        assert answer.question == question


def test_baseline_asserts_no_confidence() -> None:
    """A hardcoded 0.0 would violate principle 4 just as much as a hardcoded 0.9."""
    assert AlwaysRefuseAgent().answer("q").confidence is None


def test_baseline_claims_and_cites_nothing() -> None:
    answer = AlwaysRefuseAgent().answer("q")
    assert answer.claims == ()
    assert answer.citations == ()


def test_baseline_obeys_its_own_undeclared_number_rule() -> None:
    """The reference implementation must satisfy the contract it demonstrates."""
    assert undeclared_numbers(AlwaysRefuseAgent().answer("q")) == ()


# --- Citation --------------------------------------------------------------


def test_citation_score_is_optional_for_exact_paths() -> None:
    assert Citation(path="sql", reference="pitch:412").score is None
    assert Citation(path="vector", reference="chunk:99", score=0.83).score == 0.83
