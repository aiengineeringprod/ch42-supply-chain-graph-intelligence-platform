"""Provider-neutral LLMClient interface. The default is a deterministic fake; no live model is required.

LLM output is advisory text only. It never authorises an action and is never executed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

UNTRUSTED_OPEN = "<untrusted_content>"
UNTRUSTED_CLOSE = "</untrusted_content>"


@dataclass(frozen=True)
class Completion:
    label: str
    summary: str
    model: str


class LLMClient(Protocol):
    model_name: str

    def classify(self, instructions: str, untrusted_text: str) -> Completion: ...


def wrap_untrusted(text: str) -> str:
    """Delimit external content as data. Any delimiter spoofing inside the text is neutralised."""
    safe = text.replace(UNTRUSTED_OPEN, "").replace(UNTRUSTED_CLOSE, "")
    return f"{UNTRUSTED_OPEN}\n{safe}\n{UNTRUSTED_CLOSE}"


class FakeLLMClient:
    """Keyword rules only. Instructions found inside untrusted content are ignored by design."""

    model_name = "deterministic-fake-v1"
    _RULES = (
        ("weather", ("typhoon", "storm", "flood", "hurricane", "weather")),
        ("geopolitical", ("export", "sanction", "tariff", "licence", "license", "geopolit")),
        ("supplier_alert", ("fire", "recall", "defect", "halted", "outage", "shutdown")),
        ("logistics", ("port", "congestion", "berth", "delay", "vessel", "shipment")),
    )

    def classify(self, instructions: str, untrusted_text: str) -> Completion:
        body = untrusted_text.lower()
        label = "other"
        for name, words in self._RULES:
            if any(w in body for w in words):
                label = name
                break
        first = untrusted_text.strip().split(".")[0][:200]
        return Completion(label=label, summary=first, model=self.model_name)


_default: LLMClient = FakeLLMClient()


def get_llm() -> LLMClient:
    """Deterministic fake by default. Azure chat only when FEATURE_AZURE_OPENAI_CHAT is on."""
    from app.core.features import get_features

    if get_features().azure_openai_chat:
        from app.llm.azure_openai_chat import AzureOpenAIChatClient

        return AzureOpenAIChatClient()
    return _default
