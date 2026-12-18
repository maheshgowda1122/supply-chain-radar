"""Integration test (needs PostGIS + seed data + dbt build): the risk engine fires the right signals.

Runs in GitHub Actions. Locally: make test-db  (uses a throwaway database, not your real one).
"""
import pytest

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def result():
    from src import onboard, risk_engine
    assert onboard.main([]) == 0
    return risk_engine.run()


def _rules(result, client):
    return {(s["rule"], s["severity"]) for s in result["signals"] if s["client_id"] == client}


def test_low_water_fires_high_for_rheinchem(result):
    assert ("low_water", "high") in _rules(result, "rheinchem_demo")


def test_blocked_road_on_truck_route_fires_high(result):
    assert ("road_closure", "high") in _rules(result, "rheinchem_demo")


def test_port_congestion_fires_for_nordlink(result):
    assert ("port_congestion", "high") in _rules(result, "nordlink_demo")   # 8 ships > 1.5 x 5


def test_second_run_does_not_duplicate(result):
    from src import risk_engine
    again = risk_engine.run()
    assert again["new"] == 0 and again["still_open"] == result["open"]
