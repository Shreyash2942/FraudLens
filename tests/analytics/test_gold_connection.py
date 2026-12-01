from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from analytics.gold import GoldConnectionError, GoldReader, Settings


def fixture_reader(rows=None):
    cursor = Mock()
    cursor.poll.return_value = SimpleNamespace(operationState=2)
    cursor.fetchall.return_value = rows if rows is not None else [(1,)]
    connection = Mock()
    connection.cursor.return_value = cursor
    factory = Mock(return_value=connection)
    return GoldReader(Settings(), factory), factory, connection, cursor


@pytest.mark.parametrize("change", [{"host": "example.com"}, {"port": 0}, {"port": True}, {"username": "x;DROP"}, {"timeout_seconds": 999}])
def test_configuration_rejects_remote_or_unbounded_targets(change):
    with pytest.raises(ValueError):
        Settings(**change)


def test_ping_uses_fresh_closed_session():
    reader, factory, connection, cursor = fixture_reader()
    assert reader.ping()
    assert reader.ping()
    assert factory.call_count == 2
    assert cursor.execute.call_args.args == ("SELECT 1",)
    assert cursor.close.call_count == connection.close.call_count == 2


@pytest.mark.parametrize("operation", ["DROP TABLE gold.x", "select", "SET", "unknown"])
def test_raw_sql_cannot_open_a_connection(operation):
    reader, factory, _, _ = fixture_reader()
    with pytest.raises(ValueError):
        reader._read(operation)
    factory.assert_not_called()


def test_failure_closes_resources_and_suppresses_private_provider_message():
    reader, _, connection, cursor = fixture_reader()
    cursor.execute.side_effect = RuntimeError("PRIVATE_PASSWORD_CANARY")
    with pytest.raises(GoldConnectionError) as caught:
        reader.ping()
    assert "PRIVATE_PASSWORD_CANARY" not in str(caught.value)
    cursor.close.assert_called_once()
    connection.close.assert_called_once()


def test_running_operation_is_cancelled_on_deadline():
    reader, _, connection, cursor = fixture_reader()
    cursor.poll.return_value = SimpleNamespace(operationState=1)
    with patch("analytics.gold.time.monotonic", side_effect=[0, 61]), pytest.raises(GoldConnectionError):
        reader.ping()
    cursor.cancel.assert_called_once()
    connection.close.assert_called_once()
