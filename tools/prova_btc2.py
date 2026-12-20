"""Experiment BTC×2: BTC sobre la mescla (el de sempre) i sobre l'acompanyament (mescla − veu).

No toca el producte ni la cache del banc: les probabilitats de l'acompanyament es desen a
work/proves_btc2/<id de la cache>.npz, i el banc es passa amb `pipeline.crues` embolcallat perquè
faci servir la combinació triada.

1. calcula: per a cada cançó del banc amb àudio i veu a la cache (audio.wav, vocals.wav), BTC sobre
   l'acompanyament. Uns 20 s per cançó a la CPU.
       uv run --no-sync python tools/prova_btc2.py calcula --dataset work/bench/or.jsonl --audio work/bench/audio_or
2. bench: `tx bench --nomes-postproces` amb les probabilitats combinades.
       uv run --no-sync python tools/prova_btc2.py bench --mode mitjana --pes 0.5 --nom btc2_m05 \
           --dataset work/bench/or.jsonl --audio work/bench/audio_or
   Modes: mescla (= el producte), acomp, mitjana (pes·acomp + (1−pes)·mescla), geo (mitjana geomètrica
   amb el mateix pes, renormalitzada).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from transcriptor.cache import Cache
from transcriptor.stages.fetch import id_canco

DESTI = Path("work/proves_btc2")
log = logging.getLogger("prova_btc2")


def _cancons(dataset: Path, audio: Path) -> list[tuple[dict, Cache]]:
    sortida = []
    for linia in dataset.read_text(encoding="utf-8").splitlines():
        if not linia.strip():
            continue
        c = json.loads(linia)
        f = next(audio.glob(f"{c['id']}.*"), None)
        if f is not None:
            sortida.append((c, Cache(id_canco(str(f)))))
    return sortida


def calcula(args) -> int:
    from transcriptor.audio import escriu, llegeix
    from transcriptor.config import prepara_entorn_models
    from transcriptor.device import detecta
    from transcriptor.stages.chords import probabilitats

    perfil = detecta(args.device)
    dir_models = prepara_entorn_models()
    DESTI.mkdir(parents=True, exist_ok=True)
    for c, cache in _cancons(Path(args.dataset), Path(args.audio)):
        desti = DESTI / f"{cache.dir.name}.npz"
        mescla, veu = cache.cami("audio.wav"), cache.cami("vocals.wav")
        if desti.exists():
            continue
        if not (mescla.exists() and veu.exists()):
            print(f"  {c['id']} {c['title']}: sense àudio o veu a la cache (cal passar-hi el banc primer)")
            continue
        m, sr = llegeix(mescla)
        v, _ = llegeix(veu, sr=sr)
        n = min(len(m), len(v))
        if v.shape[1] != m.shape[1]:
            v = np.repeat(v.mean(axis=1, keepdims=True), m.shape[1], axis=1)
        with tempfile.TemporaryDirectory(prefix="tx-btc2-") as tmp:
            acomp = Path(tmp) / "acomp.wav"
            escriu(acomp, np.clip(m[:n] - v[:n], -1.0, 1.0), sr)
            probs, per_trama = probabilitats(acomp, perfil, dir_models)
        np.savez_compressed(desti, probs=probs, per_trama=per_trama)
        print(f"  {c['id']} {c['title']}: {probs.shape[0]} trames")
    return 0


def combina(mescla: np.ndarray, acomp: np.ndarray, mode: str, pes: float) -> np.ndarray:
    n = min(len(mescla), len(acomp))
    a, b = mescla[:n], acomp[:n]
    if mode == "mescla":
        return mescla
    if mode == "acomp":
        return b
    if mode == "mitjana":
        return (1 - pes) * a + pes * b
    if mode == "geo":
        g = np.exp((1 - pes) * np.log(a + 1e-9) + pes * np.log(b + 1e-9))
        return (g / g.sum(axis=1, keepdims=True)).astype(np.float32)
    raise ValueError(mode)


def bench(args) -> int:
    from transcriptor import pipeline
    from transcriptor.bench import runner

    original = pipeline.crues

    def crues(entrada, cfg, perfil, cache, *a, **k):
        dades, veu = original(entrada, cfg, perfil, cache, *a, **k)
        f = DESTI / f"{cache.dir.name}.npz"
        if args.mode != "mescla":
            if not f.exists():
                raise RuntimeError(f"Falten les probabilitats de l'acompanyament ({f}): cal `calcula`")
            dades.probs = combina(dades.probs, np.load(f)["probs"], args.mode, args.pes)
        return dades, veu

    pipeline.crues = crues
    runner.executa = pipeline.executa  # el runner l'importa per nom: el mateix objecte, que crida pipeline.crues
    ns = SimpleNamespace(config=args.config, device=args.device, ids=args.ids, dataset=args.dataset, n=args.n,
                         nom=args.nom, out=args.out, audio=args.audio, nomes_postproces=True)
    return runner.executa_bench(ns)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="ordre", required=True)
    for nom in ("calcula", "bench"):
        p = sub.add_parser(nom)
        p.add_argument("--dataset", default="work/bench/or.jsonl")
        p.add_argument("--audio", default="work/bench/audio_or")
        p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
        if nom == "bench":
            p.add_argument("--mode", default="mitjana", choices=["mescla", "acomp", "mitjana", "geo"])
            p.add_argument("--pes", type=float, default=0.5)
            p.add_argument("--nom", required=True)
            p.add_argument("--config")
            p.add_argument("--ids")
            p.add_argument("--n", type=int, default=0)
            p.add_argument("--out", default="work/bench/resultats")
    args = ap.parse_args()
    return calcula(args) if args.ordre == "calcula" else bench(args)


if __name__ == "__main__":
    sys.exit(main())
