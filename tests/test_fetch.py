"""Reintents de la descàrrega de YouTube quan respon 403 (sense xarxa: subprocess.run simulat)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from transcriptor.stages import fetch

URL = "https://www.youtube.com/watch?v=Ri-aGEvVvKM"
ERROR_403 = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


@pytest.fixture
def simula(monkeypatch):
    """Retorna una funció que fixa les respostes de yt-dlp; desa els arguments de cada crida."""
    crides: list[list[str]] = []
    monkeypatch.setattr(fetch, "ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(fetch, "converteix_a_wav", lambda origen, desti: Path(desti).write_bytes(b"wav"))

    def configura(respostes: list[tuple[int, str]]):
        def run(args, **_):
            crides.append(args)
            codi, stderr = respostes[len(crides) - 1]
            if codi == 0:
                sortida = Path(args[args.index("-o") + 1].replace("%(ext)s", "webm"))
                sortida.write_bytes(b"audio")
            return subprocess.CompletedProcess(args, codi, "Ri-aGEvVvKM\tHuracà\tSense Sal\t200\n", stderr)
        monkeypatch.setattr(fetch.subprocess, "run", run)
        return crides
    return configura


def test_403_es_reintenta_fins_que_baixa(simula, tmp_path):
    crides = simula([(1, ERROR_403), (1, ERROR_403), (0, "")])
    meta = fetch.descarrega(URL, tmp_path / "a.wav")
    assert meta["title"] == "Huracà" and (tmp_path / "a.wav").exists()
    assert len(crides) == 3
    assert "--rm-cache-dir" in crides[1]
    assert "youtube:player_client=default,-visionos" in crides[2]


def test_403_a_tots_els_intents_ajorna(simula, tmp_path):
    crides = simula([(1, ERROR_403)] * len(fetch.INTENTS_403))
    with pytest.raises(fetch.ErrorDescarrega) as e:
        fetch.descarrega(URL, tmp_path / "a.wav")
    assert not e.value.permanent
    assert len(crides) == len(fetch.INTENTS_403)


def test_altres_errors_no_es_reintenten(simula, tmp_path):
    crides = simula([(1, "ERROR: [youtube] Ri-aGEvVvKM: Video unavailable")])
    with pytest.raises(fetch.ErrorDescarrega) as e:
        fetch.descarrega(URL, tmp_path / "a.wav")
    assert e.value.permanent
    assert len(crides) == 1
