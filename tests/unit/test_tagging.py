from datetime import UTC, datetime

from place_extractor.models import NormalizedMessage, PlaceCandidate
from place_extractor.tagging import TaggingRule, apply_rules, build_rule_hints


def _candidate() -> PlaceCandidate:
    return PlaceCandidate(
        name="Walter's Coffee",
        category_hint=None,
        keywords=["kahve"],
        user_comment="sessiz ve guzel",
        confidence=0.5,
        source=NormalizedMessage(
            conversation="Ayse",
            sender="Ayse",
            sent_at=datetime(2026, 7, 6, tzinfo=UTC),
            text="Burasi kahve icin iyi",
            shared_url="https://instagram.com/reel/abc",
            share_title="Walter's Coffee Roastery",
        ),
    )


def test_apply_keyword_rule_sets_category_without_mutating_original():
    candidate = _candidate()
    rules = [
        TaggingRule(
            rule_type="keyword",
            pattern="walter",
            field="category_hint",
            action="set_category",
            value="cafe",
        )
    ]

    tagged = apply_rules([candidate], rules)

    assert tagged[0].category_hint == "cafe"
    assert candidate.category_hint is None


def test_apply_regex_rule_adds_keyword_once_and_boosts_confidence():
    candidate = _candidate()
    rules = [
        TaggingRule(
            rule_type="regex",
            pattern=r"coffee|kahve",
            field="keywords",
            action="add_keyword",
            value="coffee",
        ),
        TaggingRule(
            rule_type="keyword",
            pattern="kahve",
            field="resolution_confidence",
            action="boost_confidence",
        ),
    ]

    tagged = apply_rules([candidate], rules)

    assert tagged[0].keywords == ["kahve", "coffee"]
    assert tagged[0].confidence == 0.6


def test_build_rule_hints_returns_empty_or_rendered_prompt_block():
    assert build_rule_hints([]) == ""

    hints = build_rule_hints(
        [
            TaggingRule(
                rule_type="keyword",
                pattern="kahve",
                field="keywords",
                action="add_keyword",
                value="coffee",
            )
        ]
    )

    assert "Approved extraction-rule hints" in hints
    assert "pattern='kahve'" in hints
