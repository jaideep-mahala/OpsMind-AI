import os

DEFAULT_POOL_SIZE = 5


def get_pool_size() -> int:
    """Read DB_POOL_SIZE from the environment, falling back to the default of 5."""
    return int(os.environ.get("DB_POOL_SIZE", DEFAULT_POOL_SIZE))


def create_engine_kwargs() -> dict:
    size = get_pool_size()
    return {"pool_size": size, "max_overflow": 10, "pool_timeout": 30}
