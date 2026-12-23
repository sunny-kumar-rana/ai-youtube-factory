"""Explicit registry records for modalities without configured providers."""

from app.providers.base import (
    CostEstimate,
    GenerationInput,
    GenerationOutput,
    ProviderCapability,
    ProviderUnavailableError,
)


class UnavailableProvider:
    def __init__(self, key: str, modality: str) -> None:
        self.key = key
        self.modality = modality

    def capabilities(self) -> tuple[ProviderCapability, ...]:
        return (ProviderCapability(modality=self.modality, model="not_configured"),)

    def available(self) -> tuple[bool, str | None]:
        return False, "No provider adapter and credentials/dependencies are configured"

    def estimate(self, request: GenerationInput) -> CostEstimate:
        raise ProviderUnavailableError("Cannot estimate cost without a configured provider price model")

    def generate(self, request: GenerationInput) -> GenerationOutput:
        raise ProviderUnavailableError("No generation operation was performed; provider is not configured")

    def regenerate(self, request: GenerationInput, previous: GenerationOutput) -> GenerationOutput:
        raise ProviderUnavailableError("No regeneration operation was performed; provider is not configured")
