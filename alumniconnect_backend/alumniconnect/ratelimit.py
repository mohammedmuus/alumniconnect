from django.core.cache import cache


def over_limit(key, limit, seconds):
    """Counts one action for the key and says whether the limit for the window is passed."""
    cache_key = f"rl:{key}"
    if cache.add(cache_key, 1, seconds):
        return False
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, seconds)
        return False
    return count > limit
