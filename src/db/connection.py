"""A Postgres connection that survives the server going away."""

from peewee import InterfaceError, OperationalError
from playhouse.postgres_ext import PostgresqlExtDatabase
from playhouse.shortcuts import ReconnectMixin


class ReconnectingPostgresDatabase(ReconnectMixin, PostgresqlExtDatabase):
    """Reconnects and retries when Postgres dropped the connection.

    The bot holds one connection for its whole life. Without this, a Postgres restart
    leaves every query failing with "connection already closed" until the bot itself is
    restarted. Statements inside a transaction are never retried (see ReconnectMixin).
    """

    reconnect_errors = (
        (OperationalError, "terminat"),  # terminating connection / terminated abnormally
        (OperationalError, "server closed the connection"),
        (OperationalError, "could not receive data from server"),
        (OperationalError, "could not send data to server"),
        (OperationalError, "ssl connection has been closed"),
        (InterfaceError, "connection already closed"),
        (InterfaceError, "cursor already closed"),
    )

    def execute_sql(self, sql, params=None, commit=None, named_cursor=None):
        # ReconnectMixin.execute_sql() doesn't take the named_cursor argument that
        # PostgresqlExtDatabase.execute() always passes, so call past it.
        return self._reconnect(
            PostgresqlExtDatabase.execute_sql,
            self,
            sql,
            params,
            commit=commit,
            named_cursor=named_cursor,
        )
