import json

import httpx
import pytest
import respx

from llm_gateway.schemas.chat import ChatCompletionRequest
from llm_gateway.schemas.common import ProviderName
from llm_gateway.schemas.embeddings import EmbeddingRequest
from tests.fixtures import (
    CANONICAL_CHAT_VALUES,
    CANONICAL_EMBEDDING_VALUES,
    COMPLETION,
    DOCUMENTED_CHAT_REJECTIONS,
    EMBEDDINGS,
    STREAM,
    sse,
)


def test_forwarding_matrix_covers_every_canonical_field() -> None:
    assert set(CANONICAL_CHAT_VALUES) == set(ChatCompletionRequest.model_fields)
    assert set(CANONICAL_EMBEDDING_VALUES) == set(EmbeddingRequest.model_fields)


@pytest.mark.parametrize("provider_name", DOCUMENTED_CHAT_REJECTIONS)
@pytest.mark.parametrize("stream", [False, True])
async def test_canonical_chat_fields_are_forwarded(
    client: httpx.AsyncClient,
    upstream: respx.MockRouter,
    provider_name: ProviderName,
    stream: bool,
) -> None:
    # Exercise both limit spellings separately. DeepSeek rejects them together.
    excluded = DOCUMENTED_CHAT_REJECTIONS[provider_name] | {"provider_options"}
    excluded |= {"max_completion_tokens"} if stream else {"max_tokens", "stream", "stream_options"}
    fields = {k: v for k, v in CANONICAL_CHAT_VALUES.items() if k not in excluded}
    if provider_name == "gemini":
        fields["n"] = 2
    body = {
        **fields,
        "model": f"{provider_name}/model",
        "provider_options": CANONICAL_CHAT_VALUES["provider_options"],
    }
    wire = (
        httpx.Response(200, content=b"".join(sse(*STREAM, "[DONE]")))
        if stream
        else httpx.Response(200, json=COMPLETION)
    )
    route = upstream.post("/chat/completions").mock(return_value=wire)

    response = await client.post("/v1/chat/completions", json=body)

    assert response.status_code == 200
    expected = {**fields, "extension": provider_name, "stream": stream}
    if provider_name == "deepseek" and not stream:
        expected["max_tokens"] = expected.pop("max_completion_tokens")
    assert json.loads(route.calls.last.request.content) == expected


@pytest.mark.parametrize("provider_name", ["gemini", "openai"])
async def test_canonical_embedding_fields_are_forwarded(
    client: httpx.AsyncClient,
    upstream: respx.MockRouter,
    provider_name: ProviderName,
) -> None:
    route = upstream.post("/embeddings").respond(200, json=EMBEDDINGS)
    body = {**CANONICAL_EMBEDDING_VALUES, "model": f"{provider_name}/embedding"}

    response = await client.post("/v1/embeddings", json=body)

    assert response.status_code == 200
    expected = {**CANONICAL_EMBEDDING_VALUES, "extension": provider_name}
    del expected["provider_options"]
    assert json.loads(route.calls.last.request.content) == expected
