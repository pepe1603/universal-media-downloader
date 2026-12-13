"""Tests de la capa HTTP de la API (sin red)."""

import threading
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from api import main  # noqa: E402
from api.main import create_app  # noqa: E402
from api.service import ConversionFailed, DownloadFailed  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

URL = "https://youtu.be/dQw4w9WgXcQ"
KEY = {"X-API-Key": "secreta"}


@pytest.fixture
def workdirs(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Sustituye la descarga y anota las carpetas temporales usadas."""
    seen: list[Path] = []

    def fetch(url, platform, audio_format, workdir, data_dir):
        seen.append(workdir)
        path = workdir / f"Tema.{audio_format.value}"
        path.write_bytes(b"audio")
        return path

    monkeypatch.setattr(main, "fetch_song", fetch)
    monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")
    return seen


@pytest.fixture
def client(tmp_path: Path, workdirs: list[Path]) -> TestClient:
    return TestClient(create_app("secreta", tmp_path))


def test_requires_key_to_start(monkeypatch):
    monkeypatch.delenv("UMD_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        create_app()


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "otra"}, {"X-API-Key": "ñ".encode()}])
def test_bad_key(client, workdirs, headers):
    r = client.post("/v1/download", json={"url": URL}, headers=headers)
    assert r.status_code == 401 and isinstance(r.json()["detail"], str)
    assert workdirs == []


def test_health(client):
    assert client.get("/v1/health").json() == {"status": "ok", "ffmpeg": True}


@pytest.mark.parametrize(
    "body",
    [
        {"url": "ftp://x.com"},
        {"url": "http://[abc"},
        {"url": "https://example.com/a"},
        {"url": "https://www.youtube.com/playlist?list=PLabcdefghijk"},
        {"url": URL, "format": "flac"},
        {},
    ],
)
def test_rejects(client, workdirs, body):
    r = client.post("/v1/download", json=body, headers=KEY)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert workdirs == []


@pytest.mark.parametrize("fmt, mime", [("mp3", "audio/mpeg"), ("m4a", "audio/mp4")])
def test_download_ok(client, workdirs, fmt, mime):
    r = client.post("/v1/download", json={"url": URL, "format": fmt}, headers=KEY)
    assert r.status_code == 200 and r.content == b"audio"
    assert r.headers["content-type"] == mime
    assert f'filename="Tema.{fmt}"' in r.headers["content-disposition"]
    assert not workdirs[0].exists()


@pytest.mark.parametrize("error, code", [(DownloadFailed, 502), (ConversionFailed, 500)])
def test_errors_clean_up(client, monkeypatch, error, code):
    seen: list[Path] = []

    def fail(url, platform, audio_format, workdir, data_dir):
        seen.append(workdir)
        (workdir / "a medias.part").write_bytes(b"x")
        raise error("boom")

    monkeypatch.setattr(main, "fetch_song", fail)
    r = client.post("/v1/download", json={"url": URL}, headers=KEY)
    assert (r.status_code, r.json()) == (code, {"detail": "boom"})
    assert not seen[0].exists()


def test_no_ffmpeg(client, monkeypatch):
    monkeypatch.setattr(main.shutil, "which", lambda name: None)
    assert client.post("/v1/download", json={"url": URL}, headers=KEY).status_code == 503


def test_busy(client, monkeypatch):
    started, release = threading.Semaphore(0), threading.Event()

    def slow(url, platform, audio_format, workdir, data_dir):
        started.release()
        release.wait(5)
        path = workdir / "Tema.mp3"
        path.write_bytes(b"audio")
        return path

    monkeypatch.setattr(main, "fetch_song", slow)
    codes: list[int] = []

    def call() -> None:
        codes.append(client.post("/v1/download", json={"url": URL}, headers=KEY).status_code)

    threads = [threading.Thread(target=call) for _ in range(main.MAX_CONCURRENT_DOWNLOADS)]
    for thread in threads:
        thread.start()
    for _ in threads:
        assert started.acquire(timeout=5)
    try:
        assert client.post("/v1/download", json={"url": URL}, headers=KEY).status_code == 429
    finally:
        release.set()
        for thread in threads:
            thread.join()
    assert codes == [200, 200]
    assert client.post("/v1/download", json={"url": URL}, headers=KEY).status_code == 200


def test_routes_are_versioned(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["version"] == "1.0.0"
    assert sorted(schema["paths"]) == ["/v1/download", "/v1/health"]
