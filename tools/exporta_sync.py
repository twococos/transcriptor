"""Exporta les cançons del benchmark per validar `sync` al canconer (vegeu docs/sync.md).

Per a cada cançó de work/bench/dataset.jsonl amb anàlisi a work/bench/resultats/<execució>/<id>/,
escriu una línia {id, title, capo, content, analysis (format compacte v2)} a
work/bench/sync_dataset.jsonl.

Ús: uv run --no-sync python tools/exporta_sync.py [execució]   (per defecte "final")
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from transcriptor.schema import SongAnalysis, a_compacte

BENCH = Path("work/bench")


def main() -> int:
    execucio = sys.argv[1] if len(sys.argv) > 1 else "final"
    n = 0
    with open(BENCH / "sync_dataset.jsonl", "w", encoding="utf-8") as sortida:
        for linia in open(BENCH / "dataset.jsonl", encoding="utf-8"):
            canco = json.loads(linia)
            cami = BENCH / "resultats" / execucio / str(canco["id"]) / "analysis.json"
            if not cami.is_file():
                continue
            analisi = SongAnalysis.model_validate_json(cami.read_text(encoding="utf-8"))
            fila = {"id": canco["id"], "title": canco["title"], "capo": canco["capo"] or 0,
                    "content": canco["content"], "analysis": a_compacte(analisi)}
            sortida.write(json.dumps(fila, ensure_ascii=False) + "\n")
            n += 1
    print(f"{n} cançons → {BENCH / 'sync_dataset.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
