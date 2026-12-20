"""Autoactualització de l'app (app/actualitza.py): tria de la release i script d'instal·lació."""

from pathlib import Path

from transcriptor.app import actualitza


def _release(tag, msi=True, draft=False, digest=None):
    assets = [{"name": "notes.txt", "browser_download_url": "https://x/notes.txt", "size": 3}]
    if msi:
        assets.append({"name": f"Transcriptor-{tag[1:]}.msi", "browser_download_url": f"https://x/{tag}.msi",
                       "size": 31_000_000, "digest": digest})
    return {"tag_name": tag, "draft": draft, "prerelease": True, "assets": assets}


def test_tria_la_mes_nova_amb_msi():
    releases = [_release("v0.1.22", msi=False), _release("v0.1.21", digest="sha256:ABC"), _release("v0.1.20"),
                _release("v0.1.30", draft=True)]
    v = actualitza.tria(releases, "0.1.20")
    assert v and v.versio == "0.1.21" and v.url.endswith("v0.1.21.msi") and v.sha256 == "abc"
    assert v.nom == "Transcriptor-0.1.21.msi" and v.mida == 31_000_000


def test_tria_compara_versions_com_a_nombres():
    assert actualitza.tria([_release("v0.1.9"), _release("v0.1.10")], "0.1.8").versio == "0.1.10"
    assert actualitza.tria([_release("v0.1.9")], "0.1.10") is None
    assert actualitza.tria([_release("v0.1.10")], "0.1.10") is None
    assert actualitza.tria([{"tag_name": "nightly", "assets": []}], "0.1.10") is None


def test_versio_forcada(monkeypatch):
    monkeypatch.setenv("TX_ACTUALITZA_FORCA_VERSIO", "0.1.1")
    assert actualitza.versio_actual() == "0.1.1"


def test_fallada_recent():
    extra = {"actualitzacio_fallida": {"versio": "0.1.21", "quan": 1000.0}}
    assert actualitza.fallada_recent(extra, "0.1.21", ara=1000.0 + 3600)
    assert not actualitza.fallada_recent(extra, "0.1.21", ara=1000.0 + 25 * 3600)
    assert not actualitza.fallada_recent(extra, "0.1.22", ara=1001.0)
    assert not actualitza.fallada_recent({}, "0.1.21")


def test_ha_anat_be():
    assert actualitza.ha_anat_be({"codi": 0}) and actualitza.ha_anat_be({"codi": 3010})
    assert not actualitza.ha_anat_be({"codi": 1603}) and not actualitza.ha_anat_be({})


def test_script():
    s = actualitza.script(Path(r"C:\Temp\T-0.1.21.msi"), "0.1.21", "cpu", 1234,
                          r"C:\Users\O'Neil\AppData\Local\Programs\Transcriptor\.venv\Scripts\pythonw.exe",
                          Path(r"C:\Users\O'Neil\AppData\Local\Programs\Transcriptor"), True,
                          Path(r"C:\Users\O'Neil\AppData\Roaming\Transcriptor\actualitzacio.json"))
    assert "Wait-Process -Id 1234" in s
    assert '/i "C:\\Temp\\T-0.1.21.msi" /qn /norestart DISPOSITIU=cpu' in s
    assert "O''Neil" in s  # les cometes simples, escapades per a PowerShell
    assert "-m transcriptor.app --amagat" in s
