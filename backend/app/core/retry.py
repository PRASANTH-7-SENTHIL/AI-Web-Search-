"""Controlled async retry helper for transient upstream API errors."""

import asyncio
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    *,
    retries: int = 2,
    base_delay_seconds: float = 0.4,
) -> T:
    """Retry a coroutine with exponential backoff on transient failures."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await operation()
        except Exception as exc:
            last_exc = exc
            if attempt >= retries:
                raise
            await asyncio.sleep(base_delay_seconds * (2 ** attempt))
    assert last_exc is not None
    raise last_exc
