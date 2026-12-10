from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from analytics.gold import GoldConnectionError, GoldReader, Settings, connect
from analytics.models import load_models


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


@pytest.mark.parametrize("name", ["silver.secret", "fact_transactions; DROP TABLE x", "gold_fact_transactions", "missing"])
def test_unreviewed_models_are_rejected_before_network(name):
    reader, factory, _, _ = fixture_reader()
    with pytest.raises(ValueError):
        reader.sample(name)
    factory.assert_not_called()


@pytest.mark.parametrize("limit", [0, 101, True, "5; DROP"])
def test_samples_are_bounded_before_network(limit):
    reader, factory, _, _ = fixture_reader()
    with pytest.raises(ValueError):
        reader.sample("fact_transactions", limit)
    factory.assert_not_called()


def test_selected_columns_and_model_grain_are_fixed():
    reader, _, _, cursor = fixture_reader()
    reader.sample("dim_channel", 3)
    sql = cursor.execute.call_args.args[0]
    assert sql == "SELECT `channel_event_id`, `channel_code`, `branch_id` FROM `gold`.`gold_dim_channel` LIMIT 3"
    assert "session_id" not in sql
    with pytest.raises(TypeError):
        reader.models["anything"] = reader.models["dim_channel"]


def test_registry_rejects_injected_identifiers_or_duplicate_aliases(tmp_path):
    import json
    from analytics.models import REGISTRY
    original = json.loads(REGISTRY.read_text())
    for invalid in ("gold_x;DROP", "gold_fact_transactions"):
        doc = json.loads(json.dumps(original))
        doc["models"]["dim_channel"]["alias"] = invalid
        path = tmp_path / "invalid.json"
        path.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            load_models(path)


def test_missing_kpi_relations_are_not_replaced_by_fabricated_metrics():
    models = load_models()
    assert sum(m.required for m in models.values()) == 10
    assert {m.name for m in models.values() if not m.required} == {"kpi_daily_fraud_operations", "kpi_portfolio_risk_snapshot", "kpi_executive_periods", "dim_device"}


def test_failed_session_handshake_closes_transport():
    with patch("thrift_sasl.TSaslClientTransport") as transport, \
         patch("pyhive.hive.Connection", side_effect=RuntimeError("private")), pytest.raises(RuntimeError):
        connect(Settings())
    transport.return_value.close.assert_called_once()
