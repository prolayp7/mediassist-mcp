import hashlib
import time
import uuid

from redis.asyncio import Redis

from app.config.settings import settings


class RedisRateLimiter:
    """Distributed per-user, per-tool sliding-window rate limiter."""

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

    async def is_allowed(
        self,
        user_id: str,
        tool_name: str,
        limit: int | None = None,
    ) -> bool:

        if self._closed:
            raise RuntimeError("Redis rate limiter is closed.")

        if not isinstance(user_id, str) or not user_id or len(user_id) > 256:
            raise ValueError("Invalid user ID.")

        if not isinstance(tool_name, str) or not tool_name or len(tool_name) > 128:
            raise ValueError("Invalid tool name.")

        effective_limit = (
            limit
            if limit is not None
            else settings.mcp_default_tool_rate_limit
        )

        if (
            not isinstance(effective_limit, int)
            or isinstance(effective_limit, bool)
            or effective_limit <= 0
        ):
            raise ValueError("Rate limit must be a positive integer.")

        now = int(time.time() * 1000)

        window_ms = settings.mcp_rate_limit_window * 1000

        user_hash = hashlib.sha256(
            user_id.encode("utf-8")
        ).hexdigest()

        tool_hash = hashlib.sha256(
            tool_name.encode("utf-8")
        ).hexdigest()

        key = (
            f"mediassist:mcp:rate_limit:"
            f"{user_hash}:{tool_hash}"
        )

        result = await self.redis.eval(
            self.LUA_SCRIPT,
            1,
            key,
            now,
            window_ms,
            effective_limit,
            f"{now}:{uuid.uuid4().hex}",
        )

        return bool(result)

    async def close(self) -> None:

        if not self._closed:
            await self.redis.aclose()
            self._closed = True