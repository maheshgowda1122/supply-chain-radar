"""Unit tests for the LLM guardrails: ramp rule and the agent's number check."""
from datetime import UTC, datetime

from src.agent.graph import template_fallback, validate
from src.llm.classify_roads import event_text, is_ramp_event


def _event(desc, subtitle="Köln -> Dortmund"):
    return {"road": "A1", "service": "closure", "identifier": "x",
            "payload": {"title": "A1 | X", "subtitle": subtitle, "description": desc,
                        "impact": {"symbols": ["SEPARATE", "CLOSED"]}}}


def test_ramp_phrases_are_detected():
    assert is_ramp_event(_event(["Abfahrt von der A1: AS Sereetz"]))
    assert is_ramp_event(_event(["Auffahrt auf die A1: AS Osnabrück-Nord"]))
    assert is_ramp_event(_event(["Zufahrtsstraße B1"]))
    assert is_ramp_event(_event([], subtitle="AS Unna (aus Richtung Kamen-Zentrum)"))


def test_real_closures_are_not_ramps():
    assert not is_ramp_event(_event(["Vollsperrung A1 zwischen Dreieck Bad Schwartau und AS Ratekau"]))
    assert not is_ramp_event(_event(["A1: Lübeck -> Fehmarn, zwischen AS X und AS Y"]))


def test_event_text_contains_lane_symbols():
    assert "SEPARATE, CLOSED" in event_text(_event(["Vollsperrung"]))


CONTEXT = {"water_level": {"latest_cm": 95, "trend_cm_per_hour": -2.0}, "threshold": 100}


def _state(points):
    return {"context": CONTEXT, "draft": {"title": "Low water", "evidence_points": points}}


def test_validate_accepts_numbers_from_the_data():
    assert validate(_state(["Kaub 95 cm vs limit 100 cm", "falling 2.0 cm/h"])) == {}


def test_validate_rejects_invented_numbers():
    out = validate(_state(["Kaub 95 cm", "freight costs up 37 percent"]))
    assert "37" in out["error"]


def test_validate_rejects_evidence_without_numbers():
    assert "without a number" in validate(_state(["water is low", "Kaub 95 cm"]))["error"]


def test_template_fallback_always_produces_an_alert():
    sig = {"rule": "low_water", "route_name": "R", "value": 95, "threshold": 100,
           "evidence": {"gauge": "KAUB", "latest_cm": 95, "threshold_cm": 100, "trend_cm_per_hour": -2,
                        "projected_24h_cm": 47, "latest_at": datetime.now(UTC).isoformat()}}
    out = template_fallback({"signal": sig})
    assert out["generated_by"] == "template" and "KAUB" in out["draft"]["title"]


def test_ramp_summary_never_claims_a_full_closure():
    from src.llm.classify_roads import ramp_summary
    text = ramp_summary(_event(["Abfahrt von der A1: AS Sereetz"], subtitle="AS Sereetz (aus Richtung Bad Schwartau)"))
    assert "Ramp closure only" in text and "fully closed" not in text
