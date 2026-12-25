import asyncio
import json

import httpx
import pytest
from starlette.types import Message

from llm_gateway.gateway_state import get_app_state
from tests.api.conftest import MemoryRedis, ResilientApp
from tests.api.disconnect import post_until_disconnect
from tests.fixtures import EMBEDDINGS


async def test_disconnecting_cache_waiter_leaves_the_original_request_running(
    cached: tuple[ResilientApp, MemoryRedis], issued_test_key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    gateway, _ = cached
    started, release, joined = asyncio.Event(), asyncio.Event(), asyncio.Event()
    body = {"model": "openai/embedding", "input": "matching input"}
    path = "/v1/embeddings"
    cache = get_app_state(gateway.app).response_cache
    assert cache is not None
    enter = cache.enter

    def observe_join(key: str) -> tuple[asyncio.Future[bytes | None], bool]:
        future, leader = enter(key)
        if not leader:
            joined.set()
        return future, leader

    async def upstream(_: httpx.Request) -> httpx.Response:
        started.set()
        await release.wait()
        return httpx.Response(200, json=EMBEDDINGS)

    async def send(_: Message) -> None:
        pytest.fail("The disconnected follower should receive no response")

    monkeypatch.setattr(cache, "enter", observe_join)
    route = gateway.router.post("https://openai.test/v1/embeddings").mock(side_effect=upstream)
    leader = asyncio.create_task(gateway.client.post(path, json=body))
    try:
        await asyncio.wait_for(started.wait(), 3)
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(
                post_until_disconnect(
                    gateway.app, path, json.dumps(body).encode(), issued_test_key, joined.wait, send
                ),
                3,
            )
    finally:
        release.set()
        response = await asyncio.wait_for(leader, 3)
    assert response.status_code == 200
    assert (await gateway.client.post(path, json=body)).headers["x-lgw-cache"] == "hit"
    assert route.call_count == 1
