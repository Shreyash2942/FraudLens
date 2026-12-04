"""Fixed read-only Hive operations; no arbitrary SQL or remote connection targets."""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable

from analytics.models import load_models


TRANSACTION_LIMITS = {"fact_transactions": 10000, "dim_channel": 10000, "dim_device": 10000,
                      "dim_branch": 1000, "dim_region": 1000, "fact_payment_events": 10000}


class GoldConnectionError(RuntimeError):
    """Sanitized data-access failure safe to show in the local client."""


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 10004
    username: str = "datalab"
    timeout_seconds: int = 60

    def __post_init__(self) -> None:
        if (self.host not in ("127.0.0.1", "localhost") or type(self.port) is not int or not 1 <= self.port <= 65535
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", self.username)
                or type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= 120):
            raise ValueError("BI settings require a loopback Hive target and bounded timeout")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(host=os.getenv("FRAUDLENS_BI_HOST", "127.0.0.1"), port=int(os.getenv("FRAUDLENS_BI_PORT", "10004")),
                   username=os.getenv("FRAUDLENS_BI_USER", "datalab"),
                   timeout_seconds=int(os.getenv("FRAUDLENS_BI_TIMEOUT_SECONDS", "60")))


def connect(settings: Settings):
    """Explicit socket timeout and SASL PLAIN for the sandbox's Hive auth=NONE."""
    from pyhive import hive
    from thrift.transport.TSocket import TSocket
    from thrift_sasl import TSaslClientTransport

    socket = TSocket(settings.host, settings.port)
    socket.setTimeout(settings.timeout_seconds * 1000)
    transport = TSaslClientTransport(
        lambda: hive.get_installed_sasl(host=settings.host, sasl_auth="PLAIN", service="hive",
                                       username=settings.username, password="x"), "PLAIN", socket)
    # NONE is username-only sandbox transport, not authenticated warehouse RBAC.
    try:
        return hive.Connection(thrift_transport=transport, username=settings.username, database="gold",
                               configuration={"hive.query.timeout.seconds": str(settings.timeout_seconds)})
    except Exception:
        transport.close()
        raise


class GoldReader:
    """Each operation owns and closes its session, including on failure."""

    def __init__(self, settings: Settings | None = None, factory: Callable = connect):
        self.settings = settings or Settings.from_env()
        self.factory = factory
        self.models = MappingProxyType(load_models())

    def _statement(self, operation: str, model: str | None, limit: int) -> str:
        if operation == "ping" and model is None:
            return "SELECT 1"
        if operation == "inventory" and model is None:
            return "SHOW TABLES IN `gold`"
        if operation == "alignment_daily" and model == "fact_daily_fraud_metrics":
            specification = self.models[model]
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            return f"SELECT {columns} FROM `gold`.`{specification.alias}` LIMIT 3661"
        if operation == "transaction_read" and model in TRANSACTION_LIMITS and model in self.models:
            specification = self.models[model]
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            return f"SELECT {columns} FROM `gold`.`{specification.alias}` LIMIT {TRANSACTION_LIMITS[model] + 1}"
        if operation == "operations_alerts" and model == "fact_fraud_alerts":
            specification = self.models[model]
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            return f"SELECT {columns} FROM `gold`.`{specification.alias}` LIMIT 10001"
        if operation == "operations_dimension" and model in ("dim_business_unit", "dim_analyst_team", "dim_region"):
            specification = self.models[model]
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            return f"SELECT {columns} FROM `gold`.`{specification.alias}` LIMIT 1001"
        executive = {"executive_daily": ("kpi_daily_fraud_operations", 3661),
                     "executive_periods": ("kpi_executive_periods", 122),
                     "executive_snapshot": ("kpi_portfolio_risk_snapshot", 2)}
        if operation in executive and model == executive[operation][0]:
            specification = self.models[model]
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            # The bounded result is sorted/validated in the client; avoid a Hive MR global sort.
            _, bound = executive[operation]
            return f"SELECT {columns} FROM `gold`.`{specification.alias}` LIMIT {bound}"
        if operation in ("columns", "sample", "profile") and model in self.models:
            specification = self.models[model]
            relation = f"`gold`.`{specification.alias}`"
            if operation == "columns":
                return "DESCRIBE " + relation
            if operation == "profile":
                key = f"`{specification.key}`"
                return (f"SELECT COUNT(*), COUNT(DISTINCT {key}), "
                        f"SUM(CASE WHEN {key} IS NULL THEN 1 ELSE 0 END) FROM {relation}")
            if type(limit) is not int or not 1 <= limit <= 100:
                raise ValueError("Sample size must be an integer between 1 and 100")
            columns = ", ".join(f"`{name}`" for name in specification.columns)
            return f"SELECT {columns} FROM {relation} LIMIT {limit}"
        raise ValueError("Only fixed, reviewed Gold read operations are allowed")

    def _read(self, operation: str, model: str | None = None, limit: int = 5) -> list:
        statement = self._statement(operation, model, limit)  # Reject before opening a socket.
        connection = cursor = None
        try:
            connection = self.factory(self.settings)
            cursor = connection.cursor()
            cursor.execute(statement, async_=True)
            deadline = time.monotonic() + self.settings.timeout_seconds
            # Hive TOperationState: initialized=0, running=1, pending=7; finished=2.
            while True:
                state = cursor.poll().operationState
                if state == 2:
                    break
                if state not in (0, 1, 7):
                    raise GoldConnectionError("Gold operation did not complete")
                if time.monotonic() >= deadline:
                    cursor.cancel()
                    raise GoldConnectionError("Gold read timed out; the operation was cancelled")
                time.sleep(0.1)
            return cursor.fetchall()
        except Exception:
            raise GoldConnectionError("Gold read failed; check the local Hive service, schema and timeout") from None
        finally:
            for resource in (cursor, connection):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception:
                        pass

    def ping(self) -> bool:
        return self._read("ping") == [(1,)]

    def inventory(self) -> set[str]:
        return {row[0] for row in self._read("inventory")}

    def columns(self, model: str) -> dict[str, str]:
        return {row[0]: row[1] for row in self._read("columns", model) if row[0] and not row[0].startswith("#")}

    def sample(self, model: str, limit: int = 5) -> list:
        return self._read("sample", model, limit)

    def profile(self, model: str) -> dict[str, int]:
        rows = self._read("profile", model)
        if len(rows) != 1 or len(rows[0]) != 3:
            raise GoldConnectionError("Unexpected Gold grain result")
        return dict(zip(("rows", "distinct_keys", "null_keys"), (int(value or 0) for value in rows[0])))

    def executive_daily(self) -> list[dict]:
        rows = self._read("executive_daily", "kpi_daily_fraud_operations")
        if len(rows) >= 3661:
            raise GoldConnectionError("Executive date coverage exceeds the reviewed read limit")
        columns = self.models["kpi_daily_fraud_operations"].columns
        return [dict(zip(columns, row)) for row in rows]

    def executive_data(self) -> dict[str, list[dict]]:
        data = {"daily": self.executive_daily()}
        for name, model, bound in (("periods", "kpi_executive_periods", 122),
                                   ("snapshot", "kpi_portfolio_risk_snapshot", 2)):
            rows = self._read("executive_" + name, model)
            if len(rows) >= bound:
                raise GoldConnectionError("Executive result exceeds its reviewed grain or read limit")
            data[name] = [dict(zip(self.models[model].columns, row)) for row in rows]
        return data

    def operations_alerts(self) -> list[dict]:
        rows = self._read("operations_alerts", "fact_fraud_alerts")
        if len(rows) >= 10001:
            raise GoldConnectionError("Operational alert coverage exceeds the reviewed read limit")
        columns = self.models["fact_fraud_alerts"].columns
        if any(len(row) != len(columns) for row in rows):
            raise GoldConnectionError("Unexpected operational result shape")
        return [dict(zip(columns, row)) for row in rows]

    def operations_data(self) -> dict[str, list[dict]]:
        data = {"alerts": self.operations_alerts()}
        for model in ("dim_business_unit", "dim_analyst_team", "dim_region"):
            rows = self._read("operations_dimension", model)
            columns = self.models[model].columns
            if len(rows) >= 1001 or any(len(row) != len(columns) for row in rows):
                raise GoldConnectionError("Operational lookup exceeds its reviewed bound or shape")
            data[model] = [dict(zip(columns, row)) for row in rows]
        return data

    def transactions_data(self) -> dict[str, list[dict]]:
        data = {}
        for model, bound in TRANSACTION_LIMITS.items():
            rows = self._read("transaction_read", model)
            columns = self.models[model].columns
            if len(rows) > bound or any(len(row) != len(columns) for row in rows):
                raise GoldConnectionError("Transaction data exceeds its reviewed bound or shape")
            data[model] = [dict(zip(columns, row)) for row in rows]
        return data

    def alignment_daily(self) -> list[dict]:
        rows = self._read("alignment_daily", "fact_daily_fraud_metrics")
        columns = self.models["fact_daily_fraud_metrics"].columns
        if len(rows) >= 3661 or any(len(row) != len(columns) for row in rows):
            raise GoldConnectionError("Daily alignment source exceeds its reviewed bound or shape")
        return [dict(zip(columns, row)) for row in rows]
