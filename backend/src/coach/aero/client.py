"""The language model behind Aero: a contract, the OpenAI-format client, a fake for tests.

The only module that imports the `openai` library. The "OpenAI format" is the de facto
standard HTTP API for chat models (POST {base_url}/chat/completions): Groq, Ollama and
many others speak it, so changing provider is a matter of configuration (address, key,
model name), not of code.
"""

from collections.abc import Sequence
from typing import Protocol

import openai

# One message of a conversation: {"role": "system" | "user" | "assistant", "content": ...}.
Message = dict[str, str]


class ModelError(Exception):
    """The model could not be reached, refused the request or returned no text."""


class ChatClient(Protocol):
    """What the service needs from a model: a name (part of the cache key) and a call."""

    model: str

    def complete(self, messages: Sequence[Message]) -> str:
        """The model's reply to the messages, as raw text. Raises ModelError."""
        ...


class OpenAIChatClient:
    """A chat model behind an OpenAI-format API (Groq, Ollama, OpenAI...)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 30) -> None:
        self.model = model
        # max_retries: the library retries twice, with a growing wait, on connection
        # errors, 429 (rate limit) and 5xx, before raising.
        self._client = openai.OpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=2
        )

    def complete(self, messages: Sequence[Message]) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=list(messages),  # plain dicts, the shape the library expects
                # JSON mode: the provider guarantees a syntactically valid JSON object.
                # The fields are still checked by CoachAnswer: the mode says nothing of them.
                response_format={"type": "json_object"},
            )
        except openai.OpenAIError as e:
            # Only the error type: the message may echo the request.
            raise ModelError(type(e).__name__) from e
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise ModelError("empty reply")
        return content


class FakeChatClient:
    """Test double: returns the given replies in order and records every call.

    A reply that is a ModelError is raised instead of returned. No network.
    """

    def __init__(self, replies: Sequence[str | ModelError], model: str = "fake-model") -> None:
        self.model = model
        self._replies = list(replies)
        self.calls: list[list[Message]] = []

    def complete(self, messages: Sequence[Message]) -> str:
        self.calls.append(list(messages))
        reply = self._replies.pop(0)  # IndexError: the test made more calls than planned
        if isinstance(reply, ModelError):
            raise reply
        return reply
