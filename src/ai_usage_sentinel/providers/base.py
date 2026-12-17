from typing import Protocol

class ProviderError(Exception):
    """Safe diagnostic code, never a raw provider response."""

class Provider(Protocol):
    async def read(self) -> dict: ...
