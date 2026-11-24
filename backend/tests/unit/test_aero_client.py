"""OpenAIChatClient: what it sends to the library, what it keeps of its errors. No network.

The library's client is replaced by a fake that records the arguments of
chat.completions.create and, call after call, raises the given errors then returns a
minimal response. The errors are real openai types (built by hand, never received): only
they are caught.
"""

from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from coach.aero.client import ModelError, OpenAIChatClient

URL = "http://example.invalid/v1"
REQUEST = httpx.Request("POST", f"{URL}/chat/completions")
REPLY = '{"headline": "h", "answer": "a"}'
MESSAGES = [{"role": "user", "content": "{}"}]


class _FakeCompletions:
    """Stands for client.chat.completions: records the keyword arguments of every create.

    Raises the given errors in order, one per call, then returns REPLY.
    """

    def __init__(self, *errors: openai.OpenAIError) -> None:
        self.calls: list[dict[str, Any]] = []
        self._errors = list(errors)

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self._errors:
            raise self._errors.pop(0)
        message = SimpleNamespace(content=REPLY)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _client(completions: _FakeCompletions, reasoning_effort: str | None) -> OpenAIChatClient:
    """A client whose library calls go to the fake."""
    client = OpenAIChatClient(URL, "key", "model-a", reasoning_effort)
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))  # type: ignore[assignment]
    return client


def _sent(reasoning_effort: str | None) -> dict[str, Any]:
    """The arguments the client passes to the library for one call."""
    completions = _FakeCompletions()
    _client(completions, reasoning_effort).complete(MESSAGES)
    (kwargs,) = completions.calls
    return kwargs


def _model_error(*errors: openai.OpenAIError) -> str:
    """The text of the ModelError raised by the client when the library raises errors."""
    client = _client(_FakeCompletions(*errors), "high")
    with pytest.raises(ModelError) as raised:
        client.complete(MESSAGES)
    return str(raised.value)


def _bad_request(body: dict[str, str]) -> openai.BadRequestError:
    """A 400 as the library builds it: body is the "error" object of the reply."""
    response = httpx.Response(400, request=REQUEST)
    return openai.BadRequestError("Error code: 400", response=response, body=body)


def _json_failed() -> openai.BadRequestError:
    """The 400 of Groq when a reply in JSON mode is not valid JSON."""
    return _bad_request({"code": "json_validate_failed", "message": "Failed to validate JSON"})


def test_the_provider_error_code_is_kept_but_nothing_else() -> None:
    error = _bad_request(
        {
            "code": "json_validate_failed",
            "message": "Failed to validate JSON: secret",
            "failed_generation": "secret",
        }
    )

    text = _model_error(error, error)  # twice: the first one is retried

    assert text == "BadRequestError (json_validate_failed)"
    assert "secret" not in text


def test_without_a_code_only_the_type_is_kept() -> None:
    assert _model_error(_bad_request({"message": "secret"})) == "BadRequestError"
    assert _model_error(openai.APIConnectionError(request=REQUEST)) == "APIConnectionError"


def test_a_json_validate_failed_is_retried_once_with_the_same_call() -> None:
    completions = _FakeCompletions(_json_failed())

    reply = _client(completions, "high").complete(MESSAGES)

    assert reply == REPLY
    first, second = completions.calls
    assert second == first


def test_a_second_json_validate_failed_gives_a_model_error_with_its_code() -> None:
    completions = _FakeCompletions(_json_failed(), _json_failed())

    with pytest.raises(ModelError) as raised:
        _client(completions, "high").complete(MESSAGES)

    assert raised.value.code == "json_validate_failed"
    assert len(completions.calls) == 2  # no third call


def test_another_error_is_not_retried() -> None:
    completions = _FakeCompletions(_bad_request({"code": "model_not_found"}))

    with pytest.raises(ModelError) as raised:
        _client(completions, "high").complete(MESSAGES)

    assert raised.value.code == "model_not_found"
    assert len(completions.calls) == 1


def test_the_reasoning_effort_is_sent_when_set() -> None:
    assert _sent("high")["reasoning_effort"] == "high"


@pytest.mark.parametrize("empty", ["", None])
def test_the_reasoning_effort_is_absent_when_empty(empty: str | None) -> None:
    kwargs = _sent(empty)

    assert "reasoning_effort" not in kwargs
    assert kwargs["model"] == "model-a"  # the rest of the call is unchanged


@pytest.mark.parametrize("empty", ["", None])
def test_an_empty_effort_is_stored_as_none(empty: str | None) -> None:
    # One value for "not sent": the same cache key for "" and None.
    client = OpenAIChatClient("http://example.invalid/v1", "key", "model-a", empty)

    assert client.reasoning_effort is None
