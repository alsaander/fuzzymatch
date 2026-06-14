from __future__ import annotations

from redis import asyncio as aioredis

from app.config import settings


class RedisClient:
    def __init__(self) -> None:
        self._client: aioredis.Redis | None = None

    async def _ensure_connected(self) -> aioredis.Redis:
        if self._client is None:
            self._client = await aioredis.from_url(
                settings.redis_dsn,
                decode_responses=True,
            )
        return self._client

    async def disconnect(self) -> None:
        if self._client:
            await self._client.close()
            self._client = None

    @property
    def client(self) -> aioredis.Redis:
        raise RuntimeError("Use await redis_client.get_client() instead")

    async def get_client(self) -> aioredis.Redis:
        return await self._ensure_connected()

    async def smembers(self, key: str) -> set[str]:
        c = await self.get_client()
        return await c.smembers(key)

    async def get(self, key: str) -> str | None:
        c = await self.get_client()
        return await c.get(key)

    async def setex(self, key: str, ttl: int, value: str) -> None:
        c = await self.get_client()
        await c.setex(key, ttl, value)

    async def pipeline(self):
        c = await self.get_client()
        return c.pipeline()


redis_client = RedisClient()
