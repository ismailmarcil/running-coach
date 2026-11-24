"""The language model behind Aero: a contract, the OpenAI-format client, a fake for tests.

The only module that imports the `openai` library. The "OpenAI format" is the de facto
standard HTTP API for chat models (POST {base_url}/chat/completions): Groq, Ollama and
many others speak it, so changing provider is a matter of configuration (address, key,
model name), not of code.
"""

import logging
from collections.abc import Sequence
from typing import Protocol

import openai

# Codes only: never the messages, the reply or the provider's error message.
logger = logging.getLogger(__name__)

# The provider's code when a reply in JSON mode is not valid JSON (Groq, intermittent with
# gpt-oss): the same call usually succeeds, so it is retried once.
JSON_VALIDATE_FAILED = "json_validate_failed"

# One message of a conversation: {"role": "system" | "user" | "assistant", "content": ...}.
Message = dict[str, str]


class ModelError(Exception):
    """The model could not be reached, refused the request or returned no text.

    code: the provider's error code ("json_validate_failed"), None when it gave none.
    """

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class ChatClient(Protocol):
    """What the service needs from a model: its settings (part of the cache key) and a call.

    reasoning_effort is None when the parameter is not sent (provider's default).
    """

    model: str
    reasoning_effort: str | None

    def complete(self, messages: Sequence[Message]) -> str:
        """The model's reply to the messages, as raw text. Raises ModelError."""
        ...


class OpenAIChatClient:
    """A chat model behind an OpenAI-format API (Groq, Ollama, OpenAI...)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        reasoning_effort: str | None,
        timeout_s: float = 30,
    ) -> None:
        self.model = model
        # "" (empty in .env) and None mean the same, not sent: one value, one cache key.
        self.reasoning_effort = reasoning_effort or None
        # max_retries: the library retries twice, with a growing wait, on connection
        # errors, 429 (rate limit) and 5xx, before raising.
        self._client = openai.OpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=2
        )

    def complete(self, messages: Sequence[Message]) -> str:
        """One call; a second, identical one only when the first fails with
        json_validate_failed. Any other error is raised at once: the library has already
        retried connection errors, 429 and 5xx.
        """
        try:
            return self._call(messages)
        except ModelError as e:
            if e.code != JSON_VALIDATE_FAILED:
                raise
            logger.warning("aero model: retrying after %s", JSON_VALIDATE_FAILED)
            return self._call(messages)

    def _call(self, messages: Sequence[Message]) -> str:
        """One request to the provider: the reply's text, or ModelError."""
        # Sent only when set: some providers or models refuse the parameter (Ollama).
        options = {"reasoning_effort": self.reasoning_effort} if self.reasoning_effort else {}
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=list(messages),  # plain dicts, the shape the library expects
                # JSON mode: the provider guarantees a syntactically valid JSON object.
                # The fields are still checked by CoachAnswer: the mode says nothing of them.
                response_format={"type": "json_object"},
                **options,
            )
        except openai.OpenAIError as e:
            raise _model_error(e) from e
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise ModelError("empty reply")
        return content


def _model_error(error: openai.OpenAIError) -> ModelError:
    """A ModelError with the error type, and the provider's error code when it gives one.

    Text: "BadRequestError (json_validate_failed)". Never the message nor the rest of the
    body (failed_generation...): they may echo the request, so the health data sent.
    """
    # code: set by the library on APIError (from the "error" object of the body), None
    # without one; other OpenAIError types do not have it, hence getattr.
    code = getattr(error, "code", None)
    name = type(error).__name__
    return ModelError(f"{name} ({code})" if code else name, code)


class FakeChatClient:
    """Test double: returns the given replies in order and records every call.

    A reply that is a ModelError is raised instead of returned. No network.
    """

    def __init__(
        self,
        replies: Sequence[str | ModelError],
        model: str = "fake-model",
        reasoning_effort: str | None = None,
    ) -> None:
        self.model = model
        self.reasoning_effort = reasoning_effort
        self._replies = list(replies)
        self.calls: list[list[Message]] = []

    def complete(self, messages: Sequence[Message]) -> str:
        self.calls.append(list(messages))
        reply = self._replies.pop(0)  # IndexError: the test made more calls than planned
        if isinstance(reply, ModelError):
            raise reply
        return reply
