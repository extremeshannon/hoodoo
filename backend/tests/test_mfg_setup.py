"""Owner setup counts come from the disposable database and do not expose secrets."""

from fastapi.testclient import TestClient

from tests.test_mfg_dropbox import _auth, _configure, _grant, _login


def test_setup_reports_missing_records_without_secrets(client: TestClient, tmp_path):
    _configure(tmp_path)
    email, password = _grant("staff", "mfg_admin")
    headers = _auth(_login(client, email, password))
    response = client.get("/api/mfg/setup", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    text = response.text.lower()
    assert "refresh" not in text
    assert "secret" not in text
    locations = next(row for row in body["sections"] if row["key"] == "locations")
    assert locations["state"] == ("recorded" if locations["count"] else "not_configured")
    assert locations["href"] == "#locations"
    assert body["services"]["public_storefront"] is False
    assert body["services"]["live_payments_enabled"] is False
    assert body["services"]["stripe"] == "not_configured"
    assert body["checklist"]["source"] == "existing product development requirements"
    assert body["applicable_sections"] == len(body["sections"])
    assert body["recorded_sections"] <= body["applicable_sections"]
