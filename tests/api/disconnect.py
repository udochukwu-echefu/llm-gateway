"""Send a complete ASGI request and disconnect when the test's work has started."""

from collections.abc import Awaitable, Callable

from starlette.types import ASGIApp, Message, Scope, Send


async def post_until_disconnect(
    app: ASGIApp,
    path: str,
    body: bytes,
    key: str,
    disconnect: Callable[[], Awaitable[object]],
    send: Send,
) -> None:
    received = False

    async def receive() -> Message:
        nonlocal received
        if not received:
            received = True
            return {"type": "http.request", "body": body, "more_body": False}
        await disconnect()
        return {"type": "http.disconnect"}

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"content-type", b"application/json"),
            (b"authorization", f"Bearer {key}".encode()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("gateway.test", 80),
    }
    await app(scope, receive, send)
