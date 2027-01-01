import time
import uuid

from redis.asyncio import Redis

from app.config.settings import settings


class RedisRateLimiter:
    """Distributed sliding-window rate limiter using Redis."""

    LUA_SCRIPT = """
    local key = KEYS[1]
    local now = tonumber(ARGV[1])
    local window = tonumber(ARGV[2])
    local limit = tonumber(ARGV[3])
    local member = ARGV[4]

    redis.call(
        "ZREMRANGEBYSCORE",
        key,
        "-inf",
        now - window
    )

    local count = redis.call("ZCARD", key)

    if count >= limit then
        return 0
    end

    redis.call("ZADD", key, now, member)
    redis.call("PEXPIRE", key, window)

    return 1
    """

    def __init__(self) -> None:
        self.redis = Redis.from_url(
            settings.mcp_redis_url,
            decode_responses=True,
        )
        self._closed = False

    async def is_allowed(self, user_id: str) -> bool:
        if self._closed:
            raise RuntimeError("Redis rate limiter is closed.")

        now = int(time.time() * 1000)
        window_ms = settings.mcp_rate_limit_window * 1000

        key = f"mediassist:mcp:rate_limit:{user_id}"

        result = await self.redis.eval(
            self.LUA_SCRIPT,
            1,
            key,
            now,
            window_ms,
            settings.mcp_rate_limit,
            f"{now}:{uuid.uuid4().hex}",
        )

        return bool(result)

    async def close(self) -> None:
        if not self._closed:
            await self.redis.aclose()
            self._closed = True