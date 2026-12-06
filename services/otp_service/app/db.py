"""Pool kết nối PostgreSQL (thread-safe) cho db_otp."""
from contextlib import contextmanager

from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from . import config

_pool: ThreadedConnectionPool | None = None


def pool() -> ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = ThreadedConnectionPool(1, 20, config.DB_DSN)
    return _pool


@contextmanager
def transaction():
    """Mở 1 transaction; commit khi thành công, rollback khi có exception."""
    conn = pool().getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        pool().putconn(conn)
