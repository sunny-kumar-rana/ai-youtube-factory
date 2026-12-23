"""Local provider adapters that make no external API calls."""

from app.providers.base import (
    CostEstimate,
    GenerationInput,
    GenerationOutput,
    ProviderCapability,
    ProviderUnavailableError,
)
from app.services.local_narration import espeak_status, piper_status, synthesize, synthesize_espeak


class PiperProvider:
    key = "piper"

    def capabilities(self) -> tuple[ProviderCapability, ...]:
        return (
            ProviderCapability(
                modality="tts",
                model="configured-local-voice",
                features=("scene_narration", "regeneration"),
                licensing={"voice_model_terms": "must_be_reviewed_by_operator"},
            ),
        )

    def available(self) -> tuple[bool, str | None]:
        status = piper_status()
        return (True, None) if status["available"] else (False, "Configure a local Piper binary and model")

    def estimate(self, request: GenerationInput) -> CostEstimate:
        if request.modality != "tts":
            raise ValueError("Piper supports only text-to-speech")
        return CostEstimate(amount=0, currency="USD", basis="local execution; hardware and electricity excluded", confidence="local_zero_api_cost")

    def generate(self, request: GenerationInput) -> GenerationOutput:
        if request.modality != "tts":
            raise ValueError("Piper supports only text-to-speech")
        if not request.output_path:
            raise ValueError("Piper generation requires a relative output path")
        available, reason = self.available()
        if not available:
            raise ProviderUnavailableError(reason or "Piper is unavailable")
        result = synthesize(request.prompt, request.output_path)
        return GenerationOutput(
            provider_key=self.key,
            model="configured-local-voice",
            modality="tts",
            output_path=request.output_path,
            actual_cost=0,
            currency="USD",
            licensing={"voice_model_terms": "must_be_reviewed_by_operator"},
            usage={"output_bytes": result["bytes"]},
        )

    def regenerate(self, request: GenerationInput, previous: GenerationOutput) -> GenerationOutput:
        return self.generate(request)


class EspeakProvider:
    key = "espeak-ng"

    def capabilities(self) -> tuple[ProviderCapability, ...]:
        return (
            ProviderCapability(
                modality="tts",
                model="installed-espeak-ng-voice",
                features=("scene_narration", "regeneration", "stdin_text"),
                licensing={"voice_data_terms": "review_local_eSpeak_NG_voice_data_terms"},
            ),
        )

    def available(self) -> tuple[bool, str | None]:
        status = espeak_status()
        return (True, None) if status["available"] else (False, "Install eSpeak NG locally")

    def estimate(self, request: GenerationInput) -> CostEstimate:
        if request.modality != "tts":
            raise ValueError("eSpeak NG supports only text-to-speech")
        return CostEstimate(amount=0, currency="USD", basis="local execution; hardware and electricity excluded", confidence="local_zero_api_cost")

    def generate(self, request: GenerationInput) -> GenerationOutput:
        if request.modality != "tts":
            raise ValueError("eSpeak NG supports only text-to-speech")
        if not request.output_path:
            raise ValueError("eSpeak NG generation requires a relative output path")
        available, reason = self.available()
        if not available:
            raise ProviderUnavailableError(reason or "eSpeak NG is unavailable")
        result = synthesize_espeak(request.prompt, request.output_path)
        return GenerationOutput(
            provider_key=self.key,
            model="installed-espeak-ng-voice",
            modality="tts",
            output_path=request.output_path,
            actual_cost=0,
            currency="USD",
            licensing={"voice_data_terms": "review_local_eSpeak_NG_voice_data_terms"},
            usage={"output_bytes": result["bytes"]},
        )

    def regenerate(self, request: GenerationInput, previous: GenerationOutput) -> GenerationOutput:
        return self.generate(request)
