def test_create_and_list_session(client):
    response = client.post("/api/sessions", json={})
    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "created"

    sessions = client.get("/api/sessions")
    assert sessions.status_code == 200
    assert sessions.json()[0]["id"] == created["id"]


def test_missing_session_returns_404(client):
    response = client.get("/api/sessions/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404

