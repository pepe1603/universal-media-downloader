import shutil
import subprocess

import pytest
from mutagen.wave import WAVE
from src.core import covers
from src.core.metadata import AudioMetadata, MetadataHandler, read_metadata

JPEG = covers.JPEG_MAGIC + b"imagen"


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(covers, "SECONDS_BETWEEN_SEARCHES", 0)


def test_search_term_cleans_youtube_noise():
    assert covers.search_term("Shakira - Antología (Official Video) [abc]", "Sony") == "Shakira - Antología"
    assert covers.search_term("Antología", "Shakira - Topic") == "Shakira Antología"


def test_pick_artwork_requires_artist_and_track():
    result = {"trackName": "Antologia (Remastered)", "artistName": "Shakira", "artworkUrl100": "u/100x100bb.jpg"}
    assert covers.pick_artwork([result], "Shakira - Antología") == "u/600x600bb.jpg"
    assert covers.pick_artwork([result], "Otra Persona - Antología") is None
    assert covers.pick_artwork([result], "Shakira - Inevitable") is None


def test_complete_covers_wav(console, wav_file, monkeypatch):
    MetadataHandler(console).embed_metadata(wav_file, AudioMetadata(title="Canción", artist="Art"))
    monkeypatch.setattr(covers, "fetch_cover", lambda *args: JPEG)

    summary = covers.complete_covers([wav_file], console)

    meta, has_cover = read_metadata(wav_file)
    assert (summary.covers, summary.albums, has_cover) == (1, 1, True)
    assert (meta.title, meta.artist, meta.album) == ("Canción", "Art", "Canción - Single")
    # Repetir no vuelve a buscar; reemplazar no acumula carátulas.
    assert covers.complete_covers([wav_file], console).covers == 0
    covers.complete_covers([wav_file], console, replace=True)
    assert len(WAVE(wav_file).tags.getall("APIC")) == 1


def test_album_fixed_even_without_cover(console, wav_file, monkeypatch):
    MetadataHandler(console).embed_metadata(wav_file, AudioMetadata(title="T"))
    monkeypatch.setattr(covers, "fetch_cover", lambda *args: None)
    summary = covers.complete_covers([wav_file], console)
    assert summary.not_found == [wav_file.name]
    assert read_metadata(wav_file)[0].album == "T - Single"


def test_unknown_artist_is_not_invented(console, wav_file, monkeypatch):
    monkeypatch.setattr(covers, "fetch_cover", lambda *args: None)
    covers.complete_covers([wav_file], console)
    assert "TPE1" not in WAVE(wav_file).tags


def test_pick_artwork_prefers_own_album_and_plain_version():
    def result(name, album, url):
        return {"trackName": name, "artistName": "A", "collectionName": album, "artworkUrl100": url}

    results = [result("Song (Remix)", "Remixes", "remix"), result("Song", "Hits", "hits"),
               result("Song", "Disco", "disco")]
    assert covers.pick_artwork(results, "A Song") == "hits"
    assert covers.pick_artwork(results, "A Song", "Disco") == "disco"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requiere FFmpeg")
@pytest.mark.parametrize("ext", ["mp3", "m4a", "flac", "ogg"])
def test_read_metadata_formats(console, tmp_path, ext):
    audio = tmp_path / f"a.{ext}"
    # El FFmpeg de macOS no trae libvorbis y su .ogg por defecto no es Vorbis.
    codec = ["-c:a", "vorbis", "-strict", "experimental", "-ac", "2"] if ext == "ogg" else []
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc", "-t", "0.2", *codec, str(audio)],
        check=True, capture_output=True,
    )
    cover = tmp_path / "c.jpg"
    cover.write_bytes(JPEG)
    written = AudioMetadata(title="Tít", artist="Art", album="Alb", date="2026", genre="Pop", cover_path=cover)
    assert MetadataHandler(console).embed_metadata(audio, written)

    meta, has_cover = read_metadata(audio)

    assert has_cover
    assert (meta.title, meta.artist, meta.album, meta.date, meta.genre) == ("Tít", "Art", "Alb", "2026", "Pop")
