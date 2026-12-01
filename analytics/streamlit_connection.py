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
