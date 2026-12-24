"""Tests for the reconnecting Postgres database, using the real peewee classes."""

import importlib
import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import peewee
import psycopg2
import pytest

CONNECTION_PATH = Path(__file__).parent.parent / "src" / "db" / "connection.py"


@pytest.fixture
def database(monkeypatch):
    # conftest replaces these with mocks, which would hide any mismatch with peewee
    monkeypatch.delitem(sys.modules, "playhouse.postgres_ext")
    importlib.import_module("playhouse.postgres_ext")
    spec = importlib.util.spec_from_file_location("real_db_connection", CONNECTION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ReconnectingPostgresDatabase("test")


def make_connection(error=None):
    connection = MagicMock()
    connection.cursor.return_value.execute.side_effect = error
    return connection


def use_connections(monkeypatch, database, *connections):
    connect = MagicMock(side_effect=connections)
    monkeypatch.setattr(database, "_connect", connect)
    monkeypatch.setattr(database, "_set_server_version", MagicMock())
    return connect


def test_runs_queries(monkeypatch, database):
    connection = make_connection()
    use_connections(monkeypatch, database, connection)

    database.execute(peewee.SQL("SELECT 1"))

    connection.cursor.return_value.execute.assert_called_once_with("SELECT 1", ())


@pytest.mark.parametrize(
    "error",
    [
        psycopg2.OperationalError("server closed the connection unexpectedly"),
        psycopg2.OperationalError("terminating connection due to administrator command"),
        psycopg2.InterfaceError("connection already closed"),
    ],
)
def test_reconnects_when_connection_is_lost(monkeypatch, database, error):
    replacement = make_connection()
    connect = use_connections(monkeypatch, database, make_connection(error), replacement)

    database.execute(peewee.SQL("SELECT 1"))

    assert connect.call_count == 2
    replacement.cursor.return_value.execute.assert_called_once_with("SELECT 1", ())


def test_does_not_retry_other_errors(monkeypatch, database):
    error = psycopg2.OperationalError("out of memory")
    connect = use_connections(monkeypatch, database, make_connection(error), make_connection())

    with pytest.raises(peewee.OperationalError):
        database.execute(peewee.SQL("SELECT 1"))

    assert connect.call_count == 1
