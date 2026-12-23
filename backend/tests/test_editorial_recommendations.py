from app.api.routes.workflow import _format_fit


def test_format_recommendation_uses_configured_tags_without_category_branches():
    score, matches = _format_fit(
        {"marine", "archaeology", "shipwreck"},
        {"recommendation_tags": ["marine", "archaeology", "history"]},
    )

    assert score == 0.667
    assert matches == ["archaeology", "marine"]


def test_unconfigured_custom_format_has_no_invented_fit_score():
    assert _format_fit({"general", "science"}, {}) == (0.0, [])
