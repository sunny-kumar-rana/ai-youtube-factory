from types import SimpleNamespace
from uuid import uuid4

from app.api.routes.workflow import _claim_contradictions


def _evidence(claim_text, relation, source_title):
    return SimpleNamespace(
        id=uuid4(),
        claim_text=claim_text,
        relation=relation,
        source_title=source_title,
        reliability="unassessed",
    )


def test_opposed_source_relations_on_same_linked_claim_are_flagged():
    evidence = [
        _evidence("The bridge opened in 1905", "supports", "Local archive"),
        _evidence(" the bridge   opened in 1905 ", "refutes", "Engineering report"),
    ]

    conflicts = _claim_contradictions(evidence)

    assert len(conflicts) == 1
    assert conflicts[0]["review_required"] is True
    assert {item["relation"] for item in conflicts[0]["evidence"]} == {"supports", "refutes"}


def test_unlinked_or_single_direction_evidence_is_not_called_a_contradiction():
    evidence = [
        _evidence(None, "supports", "Unlinked source"),
        _evidence("Claim X", "supports", "Source A"),
        _evidence("Claim X", "context", "Source B"),
    ]

    assert _claim_contradictions(evidence) == []
