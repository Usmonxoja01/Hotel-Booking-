"""Shared plumbing: one place that opens PostgreSQL connections."""
import psycopg


def connect(dsn: str, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(dsn, autocommit=autocommit)
