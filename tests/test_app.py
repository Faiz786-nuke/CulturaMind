import pytest

import app as culturamind


@pytest.fixture
def client(monkeypatch):
    culturamind.HISTORIES.clear()
    monkeypatch.setattr(culturamind, "get_qloo_tastes", lambda q: [])
    monkeypatch.setattr(culturamind, "get_spotify_playlist", lambda q: None)
    monkeypatch.setattr(culturamind, "get_gemini_response", lambda h: f"seen {len(h)}")
    return culturamind.app.test_client()


def test_remembers_earlier_messages(client):
    assert client.post("/api/chat", json={"message": "hi"}).get_json()["response"] == "seen 1"
    assert client.post("/api/chat", json={"message": "again"}).get_json()["response"] == "seen 3"
    assert len(client.get("/api/history").get_json()) == 4


def test_two_visitors_do_not_share_a_chat(client):
    client.post("/api/chat", json={"message": "private"})
    assert culturamind.app.test_client().get("/api/history").get_json() == []


def test_clear_empties_the_chat(client):
    client.post("/api/chat", json={"message": "hi"})
    client.post("/api/clear")
    assert client.get("/api/history").get_json() == []


def test_empty_message_is_rejected(client):
    assert client.post("/api/chat", json={"message": "  "}).status_code == 400
    assert client.post("/api/chat", data="not json").status_code == 400


def test_crisis_message_gets_helpline_and_calls_no_api(client, monkeypatch):
    def fail(*args):
        raise AssertionError("no outside API should see this message")

    for name in ("get_qloo_tastes", "get_spotify_playlist", "get_gemini_response"):
        monkeypatch.setattr(culturamind, name, fail)
    reply = client.post("/api/chat", json={"message": "I want to die"}).get_json()
    assert "14416" in reply["response"]
    assert reply["playlist"] is None


def test_errors_do_not_leak_details(client, monkeypatch):
    def boom(history):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(culturamind, "get_gemini_response", boom)
    response = client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 500
    assert "secret detail" not in response.get_data(as_text=True)
