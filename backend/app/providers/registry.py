"""Application provider registry; external providers are disabled by default."""

from app.providers.base import ProviderRegistry
from app.providers.local import EspeakProvider, PiperProvider
from app.providers.unavailable import UnavailableProvider


def build_provider_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register(PiperProvider())
    registry.register(EspeakProvider())
    for key, modality in (
        ("local-image-generation", "image"),
        ("local-video-generation", "video"),
        ("external-language-model", "language_model"),
        ("external-research", "research"),
        ("external-music", "music"),
        ("external-sound-effects", "sound_effect"),
    ):
        registry.register(UnavailableProvider(key, modality))
    return registry
