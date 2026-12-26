import asyncio
import json
import time
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace

import httpx
import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, StatusCode
from starlette.types import Message

from llm_gateway.gateway_state import get_app_state
from tests.api.conftest import FakeTime, ResilientApp
from tests.api.disconnect import post_until_disconnect
from tests.fixtures import CHAT_REQUEST, COMPLETION, STREAM, USAGE_CHUNK, sse


class DelayedStream(httpx.AsyncByteStream):
    def __init__(self, clock: FakeTime) -> None:
        self.clock = clock
        self.last_chunk_ns = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for payload in sse(*STREAM, USAGE_CHUNK, "[DONE]"):
            self.clock.now += 1
            self.last_chunk_ns = time.time_ns()
            yield payload


@pytest.fixture
def exporter(resilient: ResilientApp) -> Iterator[InMemorySpanExporter]:
    telemetry = get_app_state(resilient.app).telemetry
    assert telemetry is not None
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    telemetry.tracer = provider.get_tracer("test")
    try:
        yield exporter
    finally:
        provider.shutdown()


async def test_stream_span_includes_final_usage_and_overhead_stops_at_first_byte(
    resilient: ResilientApp,
    exporter: InMemorySpanExporter,
    issued_test_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    telemetry = get_app_state(resilient.app).telemetry
    assert telemetry is not None
    clock = SimpleNamespace(perf_counter=resilient.time.clock)
    monkeypatch.setattr("llm_gateway.observability.attempt.time", clock)
    monkeypatch.setattr("llm_gateway.observability.middleware.time", clock)
    stream = DelayedStream(resilient.time)
    resilient.router.post("https://groq.test/v1/chat/completions").mock(
        return_value=httpx.Response(200, stream=stream)
    )
    body = bytearray()

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            assert message["status"] == 200
            resilient.time.now += 2  # Response setup before the first body byte.
        elif message.get("body"):
            if not body:
                resilient.time.now += 7  # Downstream stall after the first byte.
            body.extend(message["body"])

    await post_until_disconnect(
        resilient.app,
        "/v1/chat/completions",
        json.dumps({**CHAT_REQUEST, "stream": True}).encode(),
        issued_test_key,
        asyncio.Event().wait,
        send,
    )
    assert b"[DONE]" in body
    spans = exporter.get_finished_spans()
    attempts = [s for s in spans if s.kind == SpanKind.CLIENT]
    assert len(attempts) == 1
    attempt = attempts[0]
    assert (attempt.attributes or {})["gen_ai.usage.output_tokens"] == 2
    assert (attempt.attributes or {})["lgw.outcome"] == "success"
    assert attempt.end_time is not None
    assert attempt.start_time is not None
    assert attempt.start_time <= stream.last_chunk_ns <= attempt.end_time
    metrics = telemetry.metrics.registry
    labels = {"route": "/v1/chat/completions"}
    first = metrics.get_sample_value("lgw_time_to_first_byte_seconds_sum", labels)
    duration = metrics.get_sample_value("lgw_request_duration_seconds_sum", labels)
    overhead = metrics.get_sample_value("lgw_gateway_overhead_seconds_sum", labels)
    assert first == 3
    assert duration == 13
    assert overhead == 2
    assert metrics.get_sample_value("lgw_time_to_first_byte_seconds_count", labels) == 1


async def test_each_retry_has_its_own_client_span(
    resilient: ResilientApp, exporter: InMemorySpanExporter
) -> None:
    resilient.router.post("https://groq.test/v1/chat/completions").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json=COMPLETION)]
    )

    response = await resilient.client.post("/v1/chat/completions", json=CHAT_REQUEST)

    assert response.status_code == 200
    attempts = [s for s in exporter.get_finished_spans() if s.kind == SpanKind.CLIENT]
    assert [(s.attributes or {})["lgw.attempt"] for s in attempts] == [1, 2]
    assert [(s.attributes or {})["lgw.retry"] for s in attempts] == [False, True]
    assert attempts[0].status.status_code == StatusCode.ERROR
    assert attempts[1].status.status_code != StatusCode.ERROR
    assert attempts[0].parent == attempts[1].parent
