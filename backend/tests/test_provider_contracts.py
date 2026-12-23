import pytest
from pydantic import ValidationError

from app.api.routes.workflow import ProviderConfigurationInput
from app.providers.base import (
    CostEstimate,
    GenerationInput,
    ProviderRegistry,
    ProviderUnavailableError,
)
from app.providers.local import PiperProvider
from app.providers.unavailable import UnavailableProvider


def test_provider_registry_discovers_capability_and_availability():
    registry = ProviderRegistry()
    registry.register(UnavailableProvider("image-offline", "image"))

    discovered = registry.discover()

    assert discovered == [{
        "key": "image-offline",
        "available": False,
        "unavailable_reason": "No provider adapter and credentials/dependencies are configured",
        "capabilities": [{
            "modality": "image",
            "model": "not_configured",
            "features": [],
            "max_duration_seconds": None,
            "licensing": {},
        }],
    }]


def test_unavailable_provider_never_fabricates_estimates_or_results():
    provider = UnavailableProvider("video-offline", "video")
    request = GenerationInput(prompt="Test scene", modality="video")

    with pytest.raises(ProviderUnavailableError):
        provider.estimate(request)
    with pytest.raises(ProviderUnavailableError):
        provider.generate(request)


def test_cost_estimate_rejects_negative_amount():
    with pytest.raises(ValueError, match="negative"):
        CostEstimate(amount=-1, currency="USD", basis="test")


def test_local_piper_reports_a_zero_api_cost_without_running_synthesis():
    provider = PiperProvider()
    estimate = provider.estimate(GenerationInput(prompt="A local narration", modality="tts"))

    assert provider.key == "piper"
    assert estimate.amount == 0
    assert estimate.confidence == "local_zero_api_cost"


def test_provider_configuration_rejects_credential_values_and_invalid_secret_refs():
    with pytest.raises(ValidationError):
        ProviderConfigurationInput(enabled=True, secret_value="must-not-be-stored")
    with pytest.raises(ValidationError):
        ProviderConfigurationInput(secret_ref="provider-api-key")

    valid = ProviderConfigurationInput(enabled=True, secret_ref="PROVIDER_API_KEY")
    assert valid.secret_ref == "PROVIDER_API_KEY"
