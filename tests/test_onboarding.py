"""The client YAML files are the product's contract: test that they validate, and that bad ones fail."""
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.onboard import Client

CLIENTS = sorted((Path(__file__).resolve().parents[1] / "clients").glob("*.yaml"))


@pytest.mark.parametrize("path", CLIENTS, ids=lambda p: p.stem)
def test_every_client_file_is_valid(path):
    Client.model_validate(yaml.safe_load(path.read_text()))


def _base():
    """RheinChem has every route type the tests need (barge + truck)."""
    return yaml.safe_load(next(p for p in CLIENTS if p.stem == "rheinchem_demo").read_text())


def test_barge_route_without_gauge_is_rejected():
    cfg = _base()
    barge = next(r for r in cfg["routes"] if r["mode"] == "barge")
    barge.pop("key_gauge")
    with pytest.raises(ValidationError, match="key_gauge"):
        Client.model_validate(cfg)


def test_bad_coordinates_are_rejected():
    cfg = _base()
    cfg["facilities"][0]["lat"] = 500
    with pytest.raises(ValidationError):
        Client.model_validate(cfg)


def test_client_id_must_be_a_slug():
    cfg = _base()
    cfg["client_id"] = "Rhein Chem!"
    with pytest.raises(ValidationError):
        Client.model_validate(cfg)
