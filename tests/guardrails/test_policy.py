import pytest

from llm_gateway.guardrails.policy import DEFAULTS, Action, GuardrailPolicy, Region
from llm_gateway.routing.policy import ModelPolicy


@pytest.mark.parametrize(
    ("org", "team", "expected"),
    [
        ("allow", "allow", "allow"),
        ("block", "block", "block"),
        ("redact", "redact", "redact"),
        ("allow", "block", "block"),
        ("block", "allow", "block"),
        ("allow", "redact", "redact"),
        ("redact", "allow", "redact"),
        ("redact", "block", "block"),
        ("block", "redact", "block"),
    ],
)
def test_stricter_policy_wins(org: Action, team: Action, expected: Action) -> None:
    policy = GuardrailPolicy((("email", org),), (("email", team),))

    assert policy.action("email") == expected


def test_defaults_cannot_be_loosened() -> None:
    policy = GuardrailPolicy(tuple((name, "allow") for name in DEFAULTS))

    assert all(policy.action(name) == action for name, action in DEFAULTS.items())


@pytest.mark.parametrize(
    ("org", "team", "expected"),
    [
        (None, None, ("us", "eu", "cn", "sg", "global", "unknown")),
        (("us", "eu"), None, ("us", "eu")),
        (None, ("eu",), ("eu",)),
        (("us", "eu"), ("eu", "cn"), ("eu",)),
        (("us",), ("eu",), ()),
        ((), None, ()),
        (("sg",), ("sg", "eu"), ("sg",)),
    ],
)
def test_residency_is_intersection(
    org: tuple[Region, ...] | None, team: tuple[Region, ...] | None, expected: tuple[Region, ...]
) -> None:
    policy = ModelPolicy(organization_regions=org, team_regions=team)

    assert policy.regions == expected
