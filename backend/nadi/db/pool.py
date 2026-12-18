"""Connection lifecycle for PostgreSQL clients."""

from collections.abc import Iterator
from contextlib import contextmanager

from psycopg import Connection
from psycopg_pool import ConnectionPool

from nadi.config import Settings


def _configure(conn: Connection) -> None:
    with conn.transaction():
        conn.execute("SET TIME ZONE 'UTC'")


@contextmanager
def open_pool(settings: Settings) -> Iterator[ConnectionPool[Connection]]:
    with ConnectionPool[Connection](
        settings.require_database_url(),
        min_size=1,
        max_size=4,
        open=False,
        configure=_configure,
        check=ConnectionPool.check_connection,
        kwargs={"connect_timeout": 10},
    ) as pool:
        pool.wait(timeout=15)
        yield pool
