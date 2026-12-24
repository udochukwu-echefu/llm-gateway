import httpx
import pytest
import respx

from tests.fixtures import COMPLETION, chunk, parse_events, sse

pytestmark = pytest.mark.parametrize("provider_name", ["deepseek"])


async def test_reasoning_message_is_preserved(
    client: httpx.AsyncClient, upstream: respx.MockRouter
) -> None:
    upstream.post("/chat/completions").respond(
        200,
        json={
            **COMPLETION,
            "choices": [{"index": 0, "message": {"reasoning_content": "analysis"}}],
        },
    )

    response = await client.post(
        "/v1/chat/completions",
        json={
            "model": "deepseek/model",
            "messages": [{"role": "user", "content": "Hi"}],
        },
    )

    assert response.json()["choices"][0]["message"]["reasoning_content"] == "analysis"


async def test_reasoning_delta_is_preserved(
    client: httpx.AsyncClient,
    upstream: respx.MockRouter,
) -> None:
    upstream.post("/chat/completions").respond(
        200,
        content=b"".join(
            sse(
                chunk({"reasoning_content": "analysis"}),
                "[DONE]",
            )
        ),
    )

    response = await client.post(
        "/v1/chat/completions",
        json={
            "model": "deepseek/model",
            "messages": [{"role": "user", "content": "Hi"}],
            "stream": True,
        },
    )

    assert parse_events(response.text)[0]["choices"][0]["delta"]["reasoning_content"] == "analysis"
