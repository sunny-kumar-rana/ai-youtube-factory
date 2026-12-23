"""Opt-in, local-only Ollama language-model adapter (no model downloads)."""

import json
from json import JSONDecodeError
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from app.core.config import settings
from app.providers.base import CostEstimate, LanguageModelResult, ProviderUnavailableError


class OllamaLanguageModelProvider:
    key = "ollama-local"

    def _base_url(self) -> str:
        parsed = urlparse(settings.OLLAMA_BASE_URL.rstrip("/"))
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.port is None:
            raise ProviderUnavailableError("Ollama must use an HTTP loopback address; remote and cloud endpoints are disabled")
        if parsed.username or parsed.password or parsed.path not in {"", "/"}:
            raise ProviderUnavailableError("OLLAMA_BASE_URL must be a plain local server origin")
        if not settings.OLLAMA_MODEL.strip() or ":cloud" in settings.OLLAMA_MODEL.casefold():
            raise ProviderUnavailableError("Set OLLAMA_MODEL to an already-installed local model; cloud models are disabled")
        return f"http://{parsed.netloc}"

    def available(self) -> tuple[bool, str | None]:
        try:
            base = self._base_url()
            request = Request(f"{base}/api/tags", headers={"Accept": "application/json"})
            with urlopen(request, timeout=3) as response:
                data = json.loads(response.read(1_000_001))
            models = {str(item.get("name", "")) for item in data.get("models", [])}
            configured = settings.OLLAMA_MODEL.strip()
            if configured not in models:
                return False, f"Local model '{configured}' is not installed; no download was attempted"
            return True, None
        except (ProviderUnavailableError, URLError, TimeoutError, OSError, ValueError, JSONDecodeError) as exc:
            return False, str(exc) if isinstance(exc, ProviderUnavailableError) else "Local Ollama server is unavailable"

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> CostEstimate:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token estimates cannot be negative")
        return CostEstimate(0, "USD", "local inference; electricity and model download excluded", "local_zero_api_cost")

    def generate_text(self, system_prompt: str, prompt: str) -> LanguageModelResult:
        available, reason = self.available()
        if not available:
            raise ProviderUnavailableError(reason or "Local Ollama is unavailable")
        body = json.dumps({
            "model": settings.OLLAMA_MODEL.strip(),
            "system": system_prompt,
            "prompt": prompt,
            "stream": False,
            "keep_alive": 0,
            "options": {"num_ctx": 8192, "num_predict": 8192, "temperature": 0.7},
        }).encode("utf-8")
        request = Request(
            f"{self._base_url()}/api/generate",
            data=body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=max(60, settings.OLLAMA_TIMEOUT_SECONDS)) as response:
                result = json.loads(response.read(8_000_001))
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, JSONDecodeError) as exc:
            raise ProviderUnavailableError("Local model generation failed; verify Ollama and the selected model") from exc
        text = str(result.get("response", "")).strip()
        if not result.get("done") or not text:
            raise ProviderUnavailableError("Local model returned no completed script")
        return LanguageModelResult(
            text=text,
            model=str(result.get("model", settings.OLLAMA_MODEL)),
            input_tokens=result.get("prompt_eval_count"),
            output_tokens=result.get("eval_count"),
        )
