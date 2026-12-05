"""Streamlit connection facade; no shared network cursor or indefinitely cached data."""
from streamlit.connections import BaseConnection

from analytics.gold import GoldReader


class HiveGoldConnection(BaseConnection[GoldReader]):
    def _connect(self, **kwargs) -> GoldReader:
        return GoldReader()

    def ping(self) -> bool:
        return self._instance.ping()

    def inventory(self) -> set[str]:
        return self._instance.inventory()

    @property
    def models(self):
        return self._instance.models

    def columns(self, model: str) -> dict[str, str]:
        return self._instance.columns(model)

    def sample(self, model: str, limit: int = 5) -> list:
        return self._instance.sample(model, limit)

    def executive_daily(self) -> list[dict]:
        return self._instance.executive_daily()

    def executive_data(self) -> dict[str, list[dict]]:
        return self._instance.executive_data()

    def operations_alerts(self) -> list[dict]:
        return self._instance.operations_alerts()

    def operations_data(self) -> dict[str, list[dict]]:
        return self._instance.operations_data()

    def transactions_data(self) -> dict[str, list[dict]]:
        return self._instance.transactions_data()
