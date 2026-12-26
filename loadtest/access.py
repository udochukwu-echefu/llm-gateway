"""Extract only benchmark access metadata; never persist credentials or payloads."""

import json
import math
from collections.abc import Sequence
from typing import Any, cast

from loadtest.runtime import REPLICAS, compose


def access_rows(artifact: str, start: float, replicas: int) -> list[dict[str, Any]]:
    output = compose("logs", "--no-log-prefix", "--since", str(int(start)), *REPLICAS[:replicas])
    rows: list[dict[str, Any]] = []
    for line in output.splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        row = cast(dict[str, object], data)
        if row.get("event") != "request":
            continue
        request_id = row.get("request_id")
        overhead = row.get("overhead_ms")
        if (
            isinstance(request_id, str)
            and request_id.startswith(artifact + "-request-")
            and isinstance(overhead, (float, int))
            and not isinstance(overhead, bool)
            and math.isfinite(overhead)
            and overhead >= 0
        ):
            rows.append(
                {
                    name: row.get(name)
                    for name in (
                        "request_id",
                        "overhead_ms",
                        "key_cache",
                        "status",
                        "rpm_admitted_at_us",
                    )
                }
            )
    return rows


def percentiles(values: Sequence[float]) -> dict[str, float | None]:
    """Linear interpolation of sorted exact observations (same convention as k6)."""
    ordered = sorted(values)
    if not ordered:
        return {f"p{p}": None for p in (50, 95, 99)}
    result: dict[str, float | None] = {}
    for p in (50, 95, 99):
        rank = (len(ordered) - 1) * p / 100
        left = math.floor(rank)
        result[f"p{p}"] = ordered[left] + (ordered[math.ceil(rank)] - ordered[left]) * (rank - left)
    return result


def cache_breakdown(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {
        kind: {"count": len(values), **percentiles(values)}
        for kind in ("hit", "miss")
        for values in [[float(row["overhead_ms"]) for row in rows if row["key_cache"] == kind]]
    }
