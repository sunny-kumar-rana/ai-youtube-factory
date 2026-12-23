"""Typed contracts for provider discovery, costing, generation and regeneration.

Implementations must report licensing and actual usage. A provider that lacks
credentials or local dependencies must report unavailable rather than fabricate
a result or mark a generation request successful.
"""

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderCapability:
    modality: str
    model: str
    features: tuple[str, ...] = ()
    max_duration_seconds: int | None = None
    licensing: dict[str, str | bool | None] = field(default_factory=dict)


@dataclass(frozen=True)
class CostEstimate:
    amount: float
    currency: str
    basis: str
    confidence: str = "provider_quote"

    def __post_init__(self) -> None:
        if self.amount < 0:
            raise ValueError("Estimated cost cannot be negative")


@dataclass(frozen=True)
class GenerationInput:
    prompt: str
    modality: str
    output_path: str | None = None
    duration_seconds: float | None = None
    references: tuple[str, ...] = ()
    seed: int | None = None
    regeneration_of: str | None = None


@dataclass(frozen=True)
class GenerationOutput:
    provider_key: str
    model: str
    modality: str
    output_path: str
    actual_cost: float
    currency: str
    licensing: dict[str, str | bool | None]
    usage: dict[str, int | float | str] = field(default_factory=dict)
    provider_request_id: str | None = None


@runtime_checkable
class GenerationProvider(Protocol):
    key: str

    def capabilities(self) -> tuple[ProviderCapability, ...]: ...

    def available(self) -> tuple[bool, str | None]: ...

    def estimate(self, request: GenerationInput) -> CostEstimate: ...

    def generate(self, request: GenerationInput) -> GenerationOutput: ...

    def regenerate(
        self,
        request: GenerationInput,
        previous: GenerationOutput,
    ) -> GenerationOutput: ...


class ProviderUnavailableError(RuntimeError):
    """Raised when a provider cannot run with current local configuration."""


@dataclass(frozen=True)
class LanguageModelResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@runtime_checkable
class LanguageModelProvider(Protocol):
    key: str

    def available(self) -> tuple[bool, str | None]: ...

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> CostEstimate: ...

    def generate_text(self, system_prompt: str, prompt: str) -> LanguageModelResult: ...


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, GenerationProvider] = {}

    def register(self, provider: GenerationProvider) -> None:
        if provider.key in self._providers:
            raise ValueError(f"Provider already registered: {provider.key}")
        self._providers[provider.key] = provider

    def get(self, key: str) -> GenerationProvider:
        try:
            return self._providers[key]
        except KeyError as exc:
            raise ProviderUnavailableError(f"Provider is not registered: {key}") from exc

    def discover(self) -> list[dict[str, object]]:
        discovered = []
        for key, provider in sorted(self._providers.items()):
            available, reason = provider.available()
            discovered.append({
                "key": key,
                "available": available,
                "unavailable_reason": reason,
                "capabilities": [
                    {
                        "modality": cap.modality,
                        "model": cap.model,
                        "features": list(cap.features),
                        "max_duration_seconds": cap.max_duration_seconds,
                        "licensing": cap.licensing,
                    }
                    for cap in provider.capabilities()
                ],
            })
        return discovered
