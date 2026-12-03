import pytest
import requests

from tracker import clients


class FakeResponse:
    def __init__(self, status, data=None):
        self.status_code, self.data, self.headers = status, data or {}, {}

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


def client_with(responses, tmp_path, monkeypatch):
    monkeypatch.setattr(clients.time, "sleep", lambda s: None)
    client = clients.CachedClient("test", min_delay=0, cache_dir=tmp_path)
    queue = list(responses)
    client.session.get = lambda url, params, timeout: queue.pop(0)
    return client


def test_busy_server_is_retried_and_the_answer_cached(tmp_path, monkeypatch):
    client = client_with([FakeResponse(503), FakeResponse(503), FakeResponse(200, {"ok": 1})], tmp_path, monkeypatch)
    assert client.get("https://x", {"a": 1}) == {"ok": 1}
    assert client.get("https://x", {"a": 1}) == {"ok": 1}   # from the cache: no fourth response needed


def test_server_busy_every_time_raises_and_caches_nothing(tmp_path, monkeypatch):
    client = client_with([FakeResponse(503)] * clients.MAX_TRIES, tmp_path, monkeypatch)
    with pytest.raises(requests.HTTPError):
        client.get("https://x", {"a": 1})
    assert list((tmp_path / "test").iterdir()) == []


def test_not_found_is_an_empty_answer(tmp_path, monkeypatch):
    assert client_with([FakeResponse(404)], tmp_path, monkeypatch).get("https://x", {}) == {}


def test_refresh_fetches_again_and_overwrites_the_cache(tmp_path, monkeypatch):
    client_with([FakeResponse(200, {"v": 1})], tmp_path, monkeypatch).get("https://x", {})
    fresh = client_with([FakeResponse(200, {"v": 2})], tmp_path, monkeypatch)
    fresh.refresh = True
    assert fresh.get("https://x", {}) == {"v": 2}
    assert client_with([], tmp_path, monkeypatch).get("https://x", {}) == {"v": 2}
