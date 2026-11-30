from django.core.cache import cache

LOCKOUT_LIMIT = 5
LOCKOUT_SECONDS = 5 * 60


def _fail_key(username: str) -> str:
    return f"login_failures:{username.strip().lower()}"


def _lock_key(username: str) -> str:
    return f"login_locked:{username.strip().lower()}"


def is_locked_out(username: str) -> bool:
    if not username:
        return False
    return cache.get(_lock_key(username)) is not None


def register_failed_login(username: str) -> None:
    if not username:
        return
    key = _fail_key(username)
    failures = cache.get(key, 0) + 1
    cache.set(key, failures, timeout=LOCKOUT_SECONDS)
    if failures >= LOCKOUT_LIMIT:
        cache.set(_lock_key(username), True, timeout=LOCKOUT_SECONDS)
        cache.delete(key)


def clear_login_failures(username: str) -> None:
    if not username:
        return
    cache.delete(_fail_key(username))
    cache.delete(_lock_key(username))
