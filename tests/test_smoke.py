"""Tests de fumée : lancer avec `python -m pytest tests` ou `python tests/test_smoke.py`."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app, validate, parse, InvalidInput, DEFAULTS


def test_validate_rejects_bad_input():
    for bad in (dict(kind="x"), dict(W="7"), dict(level="9"), dict(seed="-1"), dict(onset_day="nan")):
        p = parse({**DEFAULTS, **bad})
        try:
            validate(p); raise AssertionError(bad)
        except InvalidInput:
            pass


def test_api_and_page():
    c = app.test_client()
    assert c.get("/api/health").json["status"] == "ok"
    r = c.post("/api/simulate", json=dict(kind="bias", level=3, coordinated=True, detector="rf"))
    assert r.status_code == 200
    j = r.get_json()
    assert j["incident"]["events"] and j["incident"]["severity"]["label"]
    assert c.post("/api/simulate", json=dict(kind="zzz")).status_code == 400
    page = c.post("/simulate", data=dict(kind="drift", level="3", coordinated="on", detector="rf", mitigation="on"))
    assert page.status_code == 200 and b"Incident Timeline" in page.data and b"pbCanvas" in page.data
    assert c.post("/export", data=dict(kind="noise", detector="lr")).status_code == 200


if __name__ == "__main__":
    test_validate_rejects_bad_input(); test_api_and_page(); print("tests OK")
