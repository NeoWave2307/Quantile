from contextlib import contextmanager

import pandas as pd
import psycopg2.extensions as ext
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from . import config

# NUMERIC columns come back as float, not Decimal
ext.register_type(ext.new_type(ext.DECIMAL.values, "DEC2FLOAT",
                               lambda v, c: float(v) if v is not None else None))
_pool = None


def pool():
    global _pool
    if _pool is None:
        if not config.DB_DSN:
            raise RuntimeError("Set the QUANTILE_DB environment variable (database connection string).")
        _pool = ThreadedConnectionPool(1, 8, config.DB_DSN)
    return _pool


@contextmanager
def cursor():
    """One transaction: commits on success, rolls back on any error."""
    con = pool().getconn()
    try:
        with con.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        pool().putconn(con)


def rows(sql, params=()):
    with cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def frame(sql, params, columns):
    return pd.DataFrame(rows(sql, params), columns=columns)


def semester_closed():
    """The semester counts as closed once any fortnight-7 row exists."""
    return rows("SELECT EXISTS(SELECT 1 FROM attendance WHERE fortnight = 7) AS c")[0]["c"]
