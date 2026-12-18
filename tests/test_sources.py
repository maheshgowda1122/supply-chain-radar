"""Unit tests for the source parsers: no network, no database."""
from src.ais_worker import find_area
from src.autobahn import to_bool, to_row
from src.gdelt import COL, N_COLUMNS, filter_and_transform, previous_slot_url
from src.pegel import extract_water_levels


def test_pegel_keeps_only_water_level_series():
    stations = [{"shortname": "KAUB", "km": 546.2, "timeseries": [
        {"shortname": "Q", "currentMeasurement": {"timestamp": "2026-12-18T10:00:00+01:00", "value": 1370}},
        {"shortname": "W", "currentMeasurement": {"timestamp": "2026-12-18T10:15:00+01:00", "value": 181,
                                                  "stateMnwMhw": "normal"}}]},
                {"shortname": "NO_DATA", "km": 1.0, "timeseries": [{"shortname": "W"}]}]
    rows = extract_water_levels(stations)
    assert len(rows) == 1
    assert rows[0]["station"] == "KAUB" and rows[0]["level_cm"] == 181


def test_autobahn_booleans_arrive_as_text():
    assert to_bool("false") is False and to_bool("true") is True and to_bool(True) is True
    assert to_bool(None) is None


def test_autobahn_row_without_start_timestamp():
    item = {"identifier": "x1", "title": "A1 | A - B", "subtitle": " Köln -> Dortmund", "isBlocked": "false",
            "future": True, "coordinate": {"lat": 51.0, "long": 7.0}}
    row = to_row("A1", "closure", item)
    assert row["subtitle"] == "Köln -> Dortmund"           # stray space stripped
    assert row["start_ts"] is None and row["is_blocked"] is False and row["lat"] == 51.0


def _gdelt_row(country="GM", root="14", code="143"):
    r = [""] * N_COLUMNS
    r[COL["event_id"]], r[COL["sqldate"]], r[COL["date_added"]] = "123", "20261218", "20261218101500"
    r[COL["country_code"]], r[COL["event_root_code"]], r[COL["event_code"]] = country, root, code
    r[COL["num_mentions"]], r[COL["lat"]], r[COL["lon"]] = "4", "50.0", "8.0"
    return r


def test_gdelt_filters_country_and_event_type():
    rows = [_gdelt_row(), _gdelt_row(country="US"), _gdelt_row(root="05"), ["too", "short"]]
    kept = filter_and_transform(rows, "f.zip")
    assert len(kept) == 1 and kept[0]["event_code"] == "143" and kept[0]["lat"] == 50.0


def test_gdelt_previous_slot():
    url = "http://data.gdeltproject.org/gdeltv2/20261218100000.export.CSV.zip"
    assert previous_slot_url(url).endswith("/20261218094500.export.CSV.zip")


def test_ais_watch_areas():
    assert find_area(60.15, 25.0) == "HELSINKI"
    assert find_area(54.0, 10.0) is None
