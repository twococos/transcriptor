"""Seccions contrastades amb les tabs: on comença cada secció i de quin tipus és.

Entra després de `structure.detecta` i abans de `postprocess/seccions.quadra` (que continua posant
les fronteres a terra). Amb l'aparellament de paraules de cada tab (alinea.py), cada línia de
l'anàlisi sap a quina secció de la tab correspon. Llavors:

- **Talls**: entre dues línies seguides hi ha frontera si ho diu més de la meitat del pes de les
  fonts que les cobreixen totes dues. `structure.detecta` vota com una font més (PES_DETECCIO).
  Les tabs sense marques de secció s'abstenen, i també quan totes dues línies són en seccions
  sense tipus ("?": acordscatala només marca les tornades; LaCuerda, només el que vol qui
  transcriu): només una frontera amb una secció amb tipus és fiable. Una zona instrumental sempre separa.
- **Noms**: el tipus més votat de cada tram (Estrofa, Tornada, Pont…). Un bloc sense nom d'una web
  que marca totes les tornades (acordscatala, en negreta) vota en contra de «Tornada»; si no queda
  cap altre candidat, el tram és una estrofa.
- **Instrumentals**: el tipus de la secció de la tab (Intro, Solo, Interludi, Outro) que té els
  acords que hi cauen.
- **Cua o cap**: si la tab escriu els acords de la zona dins la mateixa secció que la línia
  d'abans (al final d'una línia de lletra, o en una línia d'acords seguida de més lletra) o que la
  de després, la zona és la cua o el cap d'aquella secció i no un instrumental. El vot (`vot_cua`,
  de -1 a 1) el fa servir `postprocess/seccions.quadra`. Una línia d'acords al final del bloc no
  vota: moltes tabs no posen títol als solos.
"""

from __future__ import annotations

from collections import Counter

from .alinea import Alineacio

PES_DETECCIO = 0.8
MIN_APARELLADES = 0.6  # una tab amb menys lletra aparellada no vota seccions
REPETIBLES = ("Instrumental", "Pont")
NOMES_TORNADES = ("acordscatala",)  # webs que marquen totes les tornades: la resta de blocs no ho són
SENSE_LLETRA = ("Intro", "Solo", "Instrumental", "Interludi")  # una línia de lletra aquí és un desbordament


def _tipus_linia(al: Alineacio, sec: tuple[int, int]) -> str | None:
    """Tipus de la secció de la tab d'una línia de lletra (None si no en té, o si és d'instrumental:
    una sola etiqueta "Intro" sense res més s'enduria tota la lletra que ve després)."""
    tipus = al.tab.seccions[sec[0]].tipus
    return None if tipus in SENSE_LLETRA else tipus


def _vota_seccions(al: Alineacio) -> bool:
    """La tab marca prou seccions per votar: dues amb tipus, o una i blocs explícitament sense nom
    («?», acordscatala). Una sola etiqueta en una tab sense «?» no diu res de la resta."""
    amb_tipus = sum(s.tipus is not None for s in al.tab.seccions)
    return amb_tipus >= 2 or (amb_tipus >= 1 and any(s.nom == "?" for s in al.tab.seccions))


def _seccio_tab(al: Alineacio, e: dict) -> tuple[int, int] | None:
    """(secció de la tab, repetició) de la majoria de paraules d'una línia de l'anàlisi."""
    linies = [al.linia_paraula[w] for w in range(*e["word_range"]) if w in al.linia_paraula]
    if not linies:
        return None
    li = Counter(linies).most_common(1)[0][0]
    l = al.tab.linies[li]
    return (l.seccio, l.repeticio) if l.seccio is not None else None


def _vota_instrumental(al: Alineacio, e: dict, vores) -> str | None:
    """Tipus de la secció de la tab que té la majoria d'acords sense lletra dins la zona."""
    vots = Counter()
    for a in al.acords:
        t = vores[a.inici]
        l = al.tab.linies[a.linia]
        if e["start"] <= t < e["end"] and not l.text and l.seccio is not None:
            tipus = al.tab.seccions[l.seccio].tipus
            if tipus:
                vots[tipus] += vores[a.fi] - t
    return vots.most_common(1)[0][0] if vots else None


def _vota_cua(al: Alineacio, e: dict, vores, abans, despres) -> tuple[float, float]:
    """(durada dels acords de la zona que la tab posa a la secció d'abans o de després, durada dels
    que posa en una altra secció). `abans`/`despres`: (secció, repetició) de la tab a les línies veïnes."""
    linies = al.tab.linies
    continua = {}  # línia d'acords seguida de lletra de la mateixa secció i repetició

    def segueix_lletra(li: int) -> bool:
        if li not in continua:
            clau = (linies[li].seccio, linies[li].repeticio)
            continua[li] = any(l.text for l in linies[li + 1:] if (l.seccio, l.repeticio) == clau)
        return continua[li]
    cua = propi = 0.0
    for a in al.acords:
        t = vores[a.inici]
        l = linies[a.linia]
        if not (e["start"] <= t < e["end"]) or l.seccio is None:
            continue
        d = vores[a.fi] - t
        clau = (l.seccio, l.repeticio)
        if clau == despres or (clau == abans and (l.text or segueix_lletra(a.linia))):
            cua += d
        elif clau != abans:
            propi += d
    return cua, propi


def corregeix(elements: list[dict], seccions: list[dict], fonts: list[tuple[Alineacio, float]],
              vores) -> tuple[list[dict], int]:
    """Retorna (seccions noves en el format de structure.detecta, línies que canvien de tipus o de tram)."""
    fonts = [(al, w) for al, w in fonts
             if al.aparellades >= MIN_APARELLADES and _vota_seccions(al)]
    if not fonts:
        return seccions, 0
    seccio_de: dict[int, int] = {i: k for k, s in enumerate(seccions) for i in s["elements"]}
    linies = [i for i, e in enumerate(elements) if e["tipus"] == "linia"]
    per_font = [{i: _seccio_tab(al, elements[i]) for i in linies} for al, _ in fonts]

    # Talls entre línies consecutives
    talls: set[int] = set()  # índex de la línia que obre secció
    for a, b in zip(linies, linies[1:]):
        if any(elements[x]["tipus"] == "instrumental" for x in range(a + 1, b)):
            talls.add(b)
            continue
        si = PES_DETECCIO if seccio_de.get(a) != seccio_de.get(b) else 0.0
        total = PES_DETECCIO
        for (al, w), sec in zip(fonts, per_font):
            if sec[a] is None or sec[b] is None:
                continue
            if _tipus_linia(al, sec[a]) is None and _tipus_linia(al, sec[b]) is None:
                continue  # entre seccions sense nom, la tab no sap si hi ha frontera
            total += w
            if sec[a] != sec[b]:
                si += w
        if si > total / 2:
            talls.add(b)
    if linies:
        talls.add(linies[0])

    # Trams de línies i el seu tipus
    trams: list[list[int]] = []
    for i in linies:
        if i in talls or not trams:
            trams.append([i])
        else:
            trams[-1].append(i)
    noves: list[dict] = []
    for tram in trams:
        vots = Counter()
        for i in tram:
            vots[seccions[seccio_de[i]]["label"]] += PES_DETECCIO
            for (al, w), sec in zip(fonts, per_font):
                if sec[i] is not None:
                    tipus = _tipus_linia(al, sec[i])
                    if tipus and tipus != "Outro":  # una línia amb lletra no és una intro
                        vots[tipus] += w
                    elif tipus is None and al.tab.crua.lloc in NOMES_TORNADES:
                        vots["Tornada"] -= w  # un bloc sense negreta d'acordscatala no és una tornada
        candidats = [(v, t) for t, v in vots.items() if v > 0]
        etiqueta = max(candidats)[1] if candidats else "Estrofa"
        noves.append({"label": etiqueta, "elements": list(tram)})
    for i, e in enumerate(elements):
        if e["tipus"] != "instrumental":
            continue
        actual = seccions[seccio_de[i]]["label"] if i in seccio_de else "Instrumental"
        vots = Counter({actual: PES_DETECCIO})
        abans = max((l for l in linies if l < i), default=None)
        despres = min((l for l in linies if l > i), default=None)
        a_favor = total = 0.0
        for (al, w), sec in zip(fonts, per_font):
            t = _vota_instrumental(al, e, vores)
            if t:
                vots[t] += w
            cua, propi = _vota_cua(al, e, vores, sec.get(abans), sec.get(despres))
            if cua + propi > 0:
                a_favor += w * (cua - propi) / (cua + propi)
                total += w
        etiqueta = vots.most_common(1)[0][0]
        if etiqueta in ("Estrofa", "Tornada", "Pre-tornada"):
            etiqueta = actual  # una zona sense veu no és una estrofa (els acords d'una entrada)
        nova = {"label": etiqueta, "elements": [i]}
        if total:
            nova["vot_cua"] = round(a_favor / (total + PES_DETECCIO), 3)  # la detecció s'absté
        noves.append(nova)
    noves.sort(key=lambda s: s["elements"][0])

    fusionades: list[dict] = []
    for s in noves:
        if fusionades and fusionades[-1]["label"] == s["label"] and s["label"] in REPETIBLES:
            fusionades[-1]["elements"].extend(s["elements"])
        else:
            fusionades.append(s)
    # Un pont no va mai abans de la primera tornada: just abans d'una tornada és una pretornada
    for k, s in enumerate(fusionades):
        if s["label"] == "Tornada":
            break
        if s["label"] == "Pont" and k + 1 < len(fusionades) and fusionades[k + 1]["label"] == "Tornada":
            s["label"] = "Pre-tornada"
    n_estrofa = 0
    for s in fusionades:
        s["elements"].sort()
        s["start"] = elements[s["elements"][0]]["start"]
        s["end"] = elements[s["elements"][-1]]["end"]
        if s["label"] == "Estrofa":
            n_estrofa += 1
            s["name"] = f"Estrofa {n_estrofa}"
        else:
            s["name"] = s["label"]

    # Línies que canvien de tipus o de tram
    abans = {i: (seccions[seccio_de[i]]["label"], seccions[seccio_de[i]]["elements"][0]) for i in seccio_de}
    despres = {i: (s["label"], s["elements"][0]) for s in fusionades for i in s["elements"]}
    canvis = sum(abans.get(i) != despres.get(i) for i in linies)
    return fusionades, canvis
