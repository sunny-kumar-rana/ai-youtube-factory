from app.core.config import settings
from app.providers.ollama import OllamaLanguageModelProvider


def test_ollama_provider_rejects_nonlocal_and_cloud_models(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "https://example.com:443")
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen:latest")
    available, reason = OllamaLanguageModelProvider().available()
    assert not available
    assert "loopback" in reason

    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "gemma:cloud")
    available, reason = OllamaLanguageModelProvider().available()
    assert not available
    assert "cloud models are disabled" in reason


def test_ollama_cost_estimate_is_zero_api_cost():
    estimate = OllamaLanguageModelProvider().estimate_cost(1000, 3000)
    assert estimate.amount == 0
    assert estimate.confidence == "local_zero_api_cost"
