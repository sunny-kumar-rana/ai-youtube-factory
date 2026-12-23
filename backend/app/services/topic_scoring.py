from dataclasses import dataclass

CRITERIA = (
    "curiosity",
    "international_relevance",
    "originality",
    "visual_storytelling",
    "researchability",
    "documentary_depth",
    "competition_saturation",
)

_CATEGORY_DEPTH = {
    "hidden_systems_infrastructure": 0.82,
    "forgotten_history": 0.86,
    "unusual_inventions_engineering": 0.80,
    "science_technology_mysteries": 0.78,
    "extraordinary_places_communities": 0.72,
    "ordinary_things_explained": 0.63,
    "obscure_discoveries": 0.84,
}

_VISUAL_TERMS = {
    "map",
    "underground",
    "bridge",
    "machine",
    "infrastructure",
    "island",
    "space",
    "laboratory",
    "ship",
    "city",
    "tunnel",
    "invention",
}

_INTRIGUE_TERMS = {
    "hidden",
    "forgotten",
    "mystery",
    "unexplained",
    "secret",
    "strange",
    "unlikely",
    "why",
    "disappeared",
}


@dataclass(frozen=True)
class ScoreResult:
    values: dict[str, float]
    rationale: dict[str, str]
    final_score: float


def _bounded(value: float) -> float:
    return round(max(0.0, min(1.0, value)), 3)


def score_topic(
    *,
    title: str,
    summary: str | None,
    category: str,
    source_url: str | None,
    source_publisher: str | None,
) -> ScoreResult:
    """Score a topic with explicit editorial heuristics, not audience analytics."""
    text = f"{title} {summary or ''}".lower()
    words = {word.strip(".,:;!?()[]{}\"'") for word in text.split()}
    intrigue_hits = len(words & _INTRIGUE_TERMS)
    visual_hits = len(words & _VISUAL_TERMS)

    values = {
        "curiosity": _bounded(0.55 + min(intrigue_hits, 3) * 0.12),
        "international_relevance": _bounded(
            0.76 + (0.08 if any(term in text for term in ("global", "world", "international")) else 0)
        ),
        "originality": _bounded(0.58 + (0.12 if intrigue_hits else 0) + (0.08 if len(title) > 55 else 0)),
        "visual_storytelling": _bounded(0.56 + min(visual_hits, 3) * 0.12),
        "researchability": _bounded(
            0.46
            + (0.22 if source_url else 0)
            + (0.16 if summary and len(summary) >= 80 else 0)
            + (0.08 if source_publisher else 0)
        ),
        "documentary_depth": _bounded(_CATEGORY_DEPTH.get(category, 0.6)),
        "competition_saturation": _bounded(
            0.68 - (0.15 if any(term in text for term in ("celebrity", "trending", "viral")) else 0)
        ),
    }
    rationale = {
        "curiosity": f"Editorial intrigue proxy: {intrigue_hits} curiosity terms in the title/summary.",
        "international_relevance": "Starts from a global editorial baseline; explicit global framing increases it.",
        "originality": "Rewards unusual framing and longer, more specific titles; it is not a search-volume measure.",
        "visual_storytelling": f"Visual proxy: {visual_hits} map/place/object terms suggest documentary imagery.",
        "researchability": "Rewards an attributed source and a substantive summary; source quality still requires human review.",
        "documentary_depth": "Category-based editorial depth heuristic for multi-part context and causality.",
        "competition_saturation": "Low-saturation editorial proxy only; this is not verified YouTube competition analytics.",
    }
    final_score = round(sum(values.values()) / len(CRITERIA), 3)
    return ScoreResult(values=values, rationale=rationale, final_score=final_score)
