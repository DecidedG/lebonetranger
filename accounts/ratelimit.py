"""
A deliberately small rate limiter built on Django's cache.

It counts attempts in a fixed time window and answers "too many?". It is
enough to stop scripted password guessing and email flooding on a single
server. With several server processes, configure a shared cache (Redis or
Django's database cache) in settings.CACHES so the counters are shared.
"""

from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    """Best-effort client IP address."""
    if getattr(settings, "RATELIMIT_USE_FORWARDED_FOR", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            # The last entry is the one added by our own proxy, so it cannot be forged.
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")


def hit(scope, key, limit, window_seconds):
    """
    Record one attempt for (scope, key) and return True when the limit is exceeded.
    """
    cache_key = f"ratelimit:{scope}:{key}".lower()

    if cache.add(cache_key, 1, timeout=window_seconds):
        return False

    try:
        count = cache.incr(cache_key)
    except ValueError:
        # The entry expired between add() and incr(): start a new window.
        cache.set(cache_key, 1, timeout=window_seconds)
        return False

    return count > limit
