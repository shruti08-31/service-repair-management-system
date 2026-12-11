import os
from contextlib import contextmanager
from typing import Any, Callable, Sequence, TypeVar

import pandas as pd
import pyodbc

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

T = TypeVar("T")


def get_connection_string() -> str:
    server = os.getenv("SQL_SERVER", "localhost").strip()
    database = os.getenv("SQL_DATABASE", "ServiceRepairDB").strip()
    driver = os.getenv("SQL_DRIVER", "{ODBC Driver 17 for SQL Server}").strip()
    trusted = os.getenv("SQL_TRUSTED_CONNECTION", "yes").strip().lower()
    username = os.getenv("SQL_USERNAME", "").strip()
    password = os.getenv("SQL_PASSWORD", "").strip()

    if not server or not database:
        raise ValueError("SQL_SERVER and SQL_DATABASE must be configured.")

    if trusted in ("yes", "true", "1"):
        return (
            f"DRIVER={driver};"
            f"SERVER={server};"
            f"DATABASE={database};"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )

    if not username or not password:
        raise ValueError(
            "SQL_USERNAME and SQL_PASSWORD must be set when SQL_TRUSTED_CONNECTION is not 'yes'."
        )

    return (
        f"DRIVER={driver};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={username};"
        f"PWD={password};"
        "TrustServerCertificate=yes;"
    )


@contextmanager
def get_db_connection(autocommit: bool = False):
    conn = None
    try:
        conn_str = get_connection_string()
        conn = pyodbc.connect(conn_str, autocommit=autocommit, timeout=15)
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if conn is not None and not autocommit:
            try:
                conn.rollback()
            except pyodbc.Error:
                pass
        raise
    finally:
        if conn is not None:
            try:
                conn.close()
            except pyodbc.Error:
                pass


def fetch_df(sql: str, params: Sequence[Any] | None = None) -> pd.DataFrame:
    with get_db_connection(autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute(sql, list(params) if params else [])
        columns = [col[0] for col in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
        if not columns:
            return pd.DataFrame()
        normalized_rows = [tuple(r) for r in rows]
        return pd.DataFrame.from_records(normalized_rows, columns=columns)


def execute_in_transaction(work_fn: Callable[[pyodbc.Cursor], T]) -> T:
    with get_db_connection(autocommit=False) as conn:
        cursor = conn.cursor()
        return work_fn(cursor)