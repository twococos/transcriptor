"""Autoactualització de l'app d'escriptori amb les releases de GitHub.

- `cerca()` mira les releases del repo (totes són pre-releases amb el MSI adjunt, per això no serveix
  `/releases/latest`) i retorna la versió més nova que l'actual que porti un `.msi`.
- `baixa()` el descarrega a %TEMP% i en comprova la mida i el sha256 (el `digest` de l'API).
- `instal·la()` escriu un script de PowerShell (signat per Microsoft: Smart App Control el deixa córrer)
  i el llança separat de l'app. L'script espera que l'app es tanqui, fa `msiexec /i /qn` (per usuari,
  sense permisos d'administrador; el MSI torna a fer el bootstrap), desa el resultat a
  `actualitzacio.json` i torna a obrir l'app. Si el MSI falla, el MajorUpgrade es desfà i queda la
  versió anterior, que en llegir el resultat no torna a provar aquella versió fins d'aquí a 24 h.

Només s'actualitza una instal·lació feta amb el MSI (`instal_lacio()`); en desenvolupament, mai.
`TX_ACTUALITZA_FORCA_VERSIO=0.1.20` fa creure a l'app que és aquella versió (per provar-ho).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from .. import __version__
from ..versions import clau
from .settings import dir_app

log = logging.getLogger(__name__)

URL_RELEASES = "https://api.github.com/repos/twococos/transcriptor/releases?per_page=10"
FITXER_RESULTAT = "actualitzacio.json"
ESPERA_FALLADA_S = 24 * 3600


def versio_actual() -> str:
    return os.environ.get("TX_ACTUALITZA_FORCA_VERSIO") or __version__


@dataclass(frozen=True)
class Versio:
    versio: str
    url: str
    mida: int
    sha256: str | None
    nom: str


def tria(releases: list[dict], actual: str) -> Versio | None:
    """De la resposta de l'API, la release més nova que `actual` amb un MSI (sense esborranys)."""
    millor: Versio | None = None
    for r in releases:
        if r.get("draft"):
            continue
        versio = (r.get("tag_name") or "").removeprefix("v")
        if not clau(versio) or clau(versio) <= clau(actual):
            continue
        msi = next((a for a in r.get("assets") or [] if (a.get("name") or "").lower().endswith(".msi")), None)
        if not msi or not msi.get("browser_download_url"):
            continue
        digest = msi.get("digest") or ""
        sha = digest.removeprefix("sha256:").lower() if digest.startswith("sha256:") else None
        candidata = Versio(versio, msi["browser_download_url"], int(msi.get("size") or 0), sha, msi["name"])
        if millor is None or clau(versio) > clau(millor.versio):
            millor = candidata
    return millor


def cerca(timeout: float = 20) -> Versio | None:
    r = requests.get(URL_RELEASES, timeout=timeout, headers={
        "Accept": "application/vnd.github+json", "User-Agent": f"transcriptor-app/{__version__}"})
    r.raise_for_status()
    return tria(r.json(), versio_actual())


def baixa(v: Versio, desti: Path | None = None) -> Path:
    d = desti or Path(tempfile.gettempdir()) / "Transcriptor-actualitzacio"
    d.mkdir(parents=True, exist_ok=True)
    for vell in d.glob("*.msi"):  # els d'actualitzacions anteriors
        vell.unlink(missing_ok=True)
    fitxer = d / v.nom
    h = hashlib.sha256()
    with requests.get(v.url, stream=True, timeout=60,
                      headers={"User-Agent": f"transcriptor-app/{__version__}"}) as r:
        r.raise_for_status()
        with open(fitxer, "wb") as f:
            for tros in r.iter_content(1 << 20):
                f.write(tros)
                h.update(tros)
    mida = fitxer.stat().st_size
    if v.mida and mida != v.mida:
        fitxer.unlink(missing_ok=True)
        raise OSError(f"El MSI baixat fa {mida} bytes i n'hauria de fer {v.mida}")
    if v.sha256 and h.hexdigest() != v.sha256:
        fitxer.unlink(missing_ok=True)
        raise OSError("El MSI baixat no té el sha256 esperat")
    return fitxer


def instal_lacio() -> Path | None:
    """El directori d'instal·lació del MSI (%LOCALAPPDATA%\\Programs\\Transcriptor) si l'app corre des
    d'allà; si no (desenvolupament, `uv run`), None."""
    if sys.platform != "win32" or not os.environ.get("LOCALAPPDATA"):
        return None
    dir_ = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Transcriptor"
    try:
        Path(sys.executable).resolve().relative_to(dir_.resolve())
    except ValueError:
        return None
    return dir_


def dispositiu_instal_lat() -> str:
    """cpu o cuda, segons el PyTorch del .venv: que el bootstrap no torni a decidir-ho."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return "cuda" if "+cu" in version("torch") else "cpu"
    except PackageNotFoundError:
        return "auto"


def _ps(text: str) -> str:
    """Cadena literal de PowerShell entre cometes simples."""
    return "'" + str(text).replace("'", "''") + "'"


def script(msi: Path, versio: str, dispositiu: str, pid: int, pythonw: str, dir_: Path, amagat: bool,
           resultat: Path) -> str:
    registre = msi.with_suffix(".log")
    args_msi = f'/i "{msi}" /qn /norestart DISPOSITIU={dispositiu} /l*v "{registre}"'
    args_app = "-m transcriptor.app" + (" --amagat" if amagat else "")
    return f"""$ErrorActionPreference = 'Continue'
# Espera que l'app es tanqui (allibera els fitxers del .venv)
try {{ Wait-Process -Id {pid} -Timeout 180 -ErrorAction SilentlyContinue }} catch {{}}
$p = Start-Process -FilePath 'msiexec.exe' -ArgumentList {_ps(args_msi)} -Wait -PassThru
$codi = $p.ExitCode
@{{ versio = {_ps(versio)}; codi = $codi; data = (Get-Date).ToString('o') }} | ConvertTo-Json |
    Set-Content -Encoding UTF8 -Path {_ps(resultat)}
Start-Process -FilePath {_ps(pythonw)} -ArgumentList {_ps(args_app)} -WorkingDirectory {_ps(dir_)}
"""


def instal_la(msi: Path, versio: str, amagat: bool) -> None:
    """Llança l'script que instal·la el MSI quan l'app s'ha tancat. Qui crida ha de sortir de l'app."""
    dir_ = instal_lacio()
    if dir_ is None:
        raise OSError("Aquesta app no és una instal·lació del MSI")
    pythonw = str(Path(sys.executable).with_name("pythonw.exe"))
    text = script(msi, versio, dispositiu_instal_lat(), os.getpid(), pythonw, dir_, amagat,
                  dir_app() / FITXER_RESULTAT)
    fitxer = msi.with_suffix(".ps1")
    fitxer.write_text(text, encoding="utf-8-sig")  # amb BOM: PowerShell 5.1 el llegeix com a UTF-8
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    subprocess.Popen(
        [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(fitxer)],
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)
    log.info("Actualització a %s: s'instal·la %s quan es tanqui l'app", versio, msi)


def llegeix_resultat() -> dict | None:
    """El resultat d'una actualització acabada (i l'esborra): {versio, codi, data}."""
    f = dir_app() / FITXER_RESULTAT
    if not f.exists():
        return None
    try:
        dades = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        dades = None
    f.unlink(missing_ok=True)
    return dades


def ha_anat_be(resultat: dict) -> bool:
    return resultat.get("codi") in (0, 3010)  # 3010: cal reiniciar (no passa en per usuari)


def fallada_recent(extra: dict, versio: str, ara: float | None = None) -> bool:
    """Si aquesta versió ha fallat fa menys de 24 h: no es torna a provar sola."""
    f = extra.get("actualitzacio_fallida") or {}
    return f.get("versio") == versio and (ara or time.time()) - f.get("quan", 0) < ESPERA_FALLADA_S
