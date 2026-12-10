import pytest
from pathlib import Path
from unittest.mock import patch
import sqlite3
import yaml
from jinja2 import Environment

from analytics.metric_policy import audit_source, validate


def test_current_publication_contract_and_reachable_app_are_aligned():
    report = validate()
    assert report["valid"], report["errors"]
    assert report["files_checked"] >= 8


@pytest.mark.parametrize("source", ["rate = alerts / transactions", "rate = values.div(total)",
                                    "rate = source.clip(0, 100)", "rate = values.mean()", "rate = values * 100",
                                    "share = values.value_counts(normalize=True)", "x = row['total_loss_amount']"])
def test_duplicate_or_blocked_metric_logic_fails_guard(source):
    assert audit_source(source, "analytics/future_page.py", {"total_loss_amount"})


def test_source_passthrough_and_additive_counts_are_allowed():
    source = "rate = row['alert_rate_pct']\ncount = len(rows)\ncounts = values.value_counts()\ncoverage = values.notna().sum()"
    assert not audit_source(source, "analytics/future_page.py", set())


def test_exposure_dependency_drift_fails_publication_policy():
    root = Path(__file__).resolve().parents[2]
    data = yaml.safe_load((root / "dbt/models/gold/gold_exposures.yml").read_text())
    data["exposures"][0]["depends_on"].pop()
    with patch("analytics.metric_policy.yaml.safe_load", return_value=data):
        assert not validate()["valid"]


@pytest.mark.parametrize("numerator,denominator,expected", [("2.0", "1.0", 200), ("1.0", "0", 0),
                                                          ("1.0", "null", 0), ("1.0", "101.0", 0.9900990099)])
def test_actual_gold_percentage_macro_edges(numerator, denominator, expected):
    # Execute the actual Jinja macro's SQL, not a second Python percentage formula.
    root = Path(__file__).resolve().parents[2]
    macro = Environment().from_string((root / "dbt/macros/kpi_metrics.sql").read_text()).module.fraudlens_pct
    with sqlite3.connect(":memory:") as database:
        actual = database.execute("select " + macro(numerator, denominator)).fetchone()[0]
    assert actual == pytest.approx(expected)
