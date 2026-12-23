from uuid import uuid4

import pytest

from app.providers.base import LanguageModelResult, ProviderUnavailableError
from app.services.script_writer import create_finished_script


class FakeWriter:
    def __init__(self, text: str):
        self.text = text

    def generate_text(self, system_prompt: str, prompt: str) -> LanguageModelResult:
        assert "finished long-form video script" in prompt
        return LanguageModelResult(self.text, "local-test-model", 123, 456)


def _script(text: str, evidence: list[dict] | None = None):
    return create_finished_script(
        title="How a city changed",
        synopsis="A sourced account of a major change.",
        target_duration_seconds=60,
        plan={"framing": "Explain the change", "promise": "Understand why it happened"},
        profile={"audience": "Curious viewers", "voice_style": "warm documentary"},
        editorial_format={"name": "Documentary", "config": {}},
        evidence=evidence or [],
        provider=FakeWriter(text),
    )


def test_finished_script_preserves_model_text_and_metadata():
    evidence_id = str(uuid4())
    body = " ".join(["This is researched narration."] * 30)
    result = _script(f"# Opening\n\n## Context\n{body}\n\n## Evidence\n{body}\n\n## Conclusion\n{body} [source:{evidence_id}]", [{"id": evidence_id}])
    assert result["provider"] == "ollama-local"
    assert result["word_count"] > 80
    assert result["cited_evidence_ids"] == [evidence_id]


def test_finished_script_rejects_short_nonfinished_model_output():
    with pytest.raises(ValueError, match="too short"):
        _script("# Opening\n\n## Context\nTiny.\n\n## Ending\nDone.")


def test_finished_script_rejects_unknown_citations():
    body = " ".join(["This is complete researched narration."] * 35)
    with pytest.raises(ValueError, match="evidence IDs"):
        _script(f"# Opening\n## Context\n{body}\n## Evidence\n{body}\n## Conclusion\n{body} [source:{uuid4()}]")


def test_missing_local_provider_is_not_silently_replaced_with_template():
    class MissingProvider:
        def generate_text(self, system_prompt: str, prompt: str):
            raise ProviderUnavailableError("model not installed")

    with pytest.raises(ProviderUnavailableError, match="not installed"):
        create_finished_script(
            title="Topic", synopsis="", target_duration_seconds=600,
            plan={}, profile={}, editorial_format={}, evidence=[], provider=MissingProvider(),
        )
