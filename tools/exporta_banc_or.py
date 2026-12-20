"""Exporta el banc de referència fet a mà ("or") des d'un canconer de la web.

Les cançons del canconer (per defecte «Banc de referència») s'escriuen a work/bench/or.jsonl amb els
mateixos camps que work/bench/dataset.jsonl, i l'àudio que falti es baixa a work/bench/audio_or/<id>.wav
(carpeta pròpia: els id d'una BD de producció no tenen per què coincidir amb els del banc vell).

La BD s'obre només en lectura. Si n'hi ha més d'un amb el mateix títol, es pot triar per id.

Ús: uv run --no-sync python tools/exporta_banc_or.py [--db ../guitarreopuntcat/data/canconer.db]
        [--canconer "Banc de referència" | --canconer-id N] [--sense-audio]
    i després: tx bench --dataset work/bench/or.jsonl --audio work/bench/audio_or --nom or_base
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

BANC = Path("work/bench")
CAMPS = ("id", "title", "artist", "key", "capo", "language", "state", "content", "youtube_url")


def cancons(db: Path, titol: str, canconer_id: int | None) -> list[dict]:
    con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if canconer_id is None:
            files = con.execute("SELECT id FROM canconers WHERE title = ?", (titol,)).fetchall()
            if not files:
                sys.exit(f"No hi ha cap canconer «{titol}» a {db}")
            if len(files) > 1:
                sys.exit(f"Hi ha {len(files)} canconers «{titol}» (id {', '.join(str(f['id']) for f in files)}): "
                         "tria'n un amb --canconer-id")
            canconer_id = files[0]["id"]
        files = con.execute(
            f"SELECT {', '.join('s.' + c for c in CAMPS)} FROM canconer_songs cs JOIN songs s ON s.id = cs.song_id "
            "WHERE cs.canconer_id = ? ORDER BY cs.position, cs.id", (canconer_id,)).fetchall()
        return [dict(f) for f in files]
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="../guitarreopuntcat/data/canconer.db")
    ap.add_argument("--canconer", default="Banc de referència")
    ap.add_argument("--canconer-id", type=int)
    ap.add_argument("--sense-audio", action="store_true", help="no baixa l'àudio que falti")
    args = ap.parse_args()

    llista = cancons(Path(args.db), args.canconer, args.canconer_id)
    if not llista:
        sys.exit("El canconer és buit")
    BANC.mkdir(parents=True, exist_ok=True)
    with open(BANC / "or.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for c in llista:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(llista)} cançons → {BANC / 'or.jsonl'}")

    sense_url = [c for c in llista if not c["youtube_url"]]
    for c in sense_url:
        print(f"  ! {c['id']} {c['title']}: sense youtube_url (el banc la saltarà)")
    if args.sense_audio:
        return 0

    from transcriptor.stages.fetch import descarrega

    audio = BANC / "audio_or"
    audio.mkdir(exist_ok=True)
    errors = 0
    for c in llista:
        if not c["youtube_url"] or next(audio.glob(f"{c['id']}.*"), None):
            continue
        print(f"  baixant {c['id']} {c['title']}…", flush=True)
        try:
            descarrega(c["youtube_url"], audio / f"{c['id']}.wav")
        except Exception as e:  # noqa: BLE001 — una cançó que falla no atura la resta
            errors += 1
            print(f"  ! {c['id']} {c['title']}: {str(e)[:200]}")
    print(f"Àudio a {audio} ({errors} errors)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
