# Sincronització anàlisi ↔ content (Fase 8, pas 1)

`syncAnalysis(anàlisi, content, capo)` al canconer (`src/lib/transcriber/sync.ts`) calcula al moment
quan sona cada línia i cada `<ch>` del `content` actual d'una cançó, a partir de la seva anàlisi
(`song_analyses`). No desa res: si el `content` s'edita, la pròxima consulta ja reflecteix el canvi.
Pla i decisions a `.claude/PLAN_SYNC.md`.

## Com funciona

1. **Interpretació del content**: `parse()` de l'editor i expansió de les marques de repetició amb
   les regles de `text_de_content()` (`stages/lyrics_source.py`): línia sola `x2`/`2x`/`bis` →
   repeteix el bloc des de la secció o la marca anterior; `(x2)` al final → repeteix la línia. A més,
   `… x3` sense parèntesis al final d'una línia també repeteix la línia. Les entitats HTML de la BD
   (`&rsquo;`, `&Eacute;`…) es descodifiquen.
2. **Paraules**: Needleman-Wunsch amb coincidència aproximada (port de `_aparella()` de
   `lyrics_align.py`), comparant també sense accents. Les que no casen s'interpolen igual que a
   `alinea()`.
3. **Transport**: el desplaçament (0-11) amb què més acords escrits troben el seu acord a prop a
   l'anàlisi; en cas d'empat, el capo de la cançó.
4. **Acords**: temps de la paraula + fracció de lletra, ajustat al canvi concordant (majmin) més proper
   dins [−1, +1,5] pulsacions. Cadenes `G→Bm→C`: els canvis concordants següents, en ordre. Línies
   només d'acords: alineades amb els canvis de la seva franja; si un patró es toca diverses vegades,
   amb la primera.
5. **Qualitat i informe**: `coverage` (part de la lletra del content que es canta), `words` (de la que
   es canta, part aparellada amb paraules que l'ASR va sentir: `conf` no nul), `chords` (acords escrits
   que concorden). `ok = coverage ≥ 0,5 i words ≥ 0,6` (sense lletra: `chords ≥ 0,5`). L'informe dona
   les línies no cantades, els trams cantats que no són al content i els acords que no concorden.

## API

`GET /api/songs/{id}/analysis[?sync=1]` (mateix accés que `GET /api/songs/{id}`): `{ analysis, meta }`,
i amb `sync=1` també `sync` (el `SyncResult`). 404 si no hi ha anàlisi vigent (cap, o el `youtubeUrl`
ha canviat).

## Validació

```sh
# repo transcriptor
uv run --no-sync python tools/exporta_sync.py         # → work/bench/sync_dataset.jsonl
# repo canconer
npx tsx src/lib/transcriber/__tests__/sync.test.ts
npx tsx scripts/validate-sync.ts ../transcriptor/work/bench/sync_dataset.jsonl --out informe.md
```

Totes les anàlisis del benchmark es van fer amb la lletra de la BD (`lyrics_source: "db"`), així que
`missingSpans` hi és sempre buit (l'anàlisi no té paraules que no siguin al content). Les cançons
sense `ok` són les mateixes en què el transcriptor ja va aparellar poca lletra (vídeo d'una altra
versió, lletra amb estrofes de més): la qualitat de `sync` hi coincideix amb `lyrics_aparellades`.

## Resultats (2026-10-19)

Cançons: 108. Amb sincronització vàlida (`ok`): 97 (89.8 %).

| Mesura | Mediana | P10 | P90 |
|---|---|---|---|
| Cobertura (lletra que es canta) | 0.98 | 0.54 | 1.00 |
| Paraules sentides (de les cantades) | 0.90 | 0.64 | 0.97 |
| Qualitat d'acords | 0.75 | 0.46 | 0.91 |
| Temps de càlcul (ms) | 22 | 9 | 54 |

### Robustesa davant d'edicions del content

Sobre les cançons amb `ok`. *Paraules estables*: paraules de les línies no tocades que no s'han mogut més de 50 ms.

| Mutació | Què fa | Cançons | Paraules estables (mediana / P10) | Δ qualitat paraules | Δ qualitat acords | Específic |
|---|---|---|---|---|---|---|
| mou-acords | un 30 % dels acords de les línies amb lletra, a l'inici de la paraula següent | 97 | 100.0 % / 100.0 % | 0.000 | 0.000 | acords al mateix temps que abans: 91.8 % (mediana) |
| treu-linia | s'esborra una línia amb lletra a l'atzar | 97 | 100.0 % / 96.8 % | -0.001 | 0.000 |  |
| afegeix-linia | s'afegeix una línia inventada (que no es canta) enmig de la cançó | 97 | 100.0 % / 100.0 % | 0.000 | 0.000 | línia detectada com a no cantada: 100.0 % |
| faltes | sense accents ni majúscules, i un 10 % de paraules amb l'última lletra canviada | 97 | 100.0 % / 100.0 % | 0.000 | 0.000 |  |
| transport | tota la cançó transportada +2 semitons | 97 | 100.0 % / 100.0 % | 0.000 | 0.000 | transport detectat: 97.9 % |
| treu-seccions | s'esborren totes les <sec> | 97 | 100.0 % / 100.0 % | 0.000 | 0.000 |  |

### Cançons sense sincronització vàlida

| id | Títol | Lletra | Cobertura | Paraules | Acords | Línies no cantades | Trams que falten |
|---|---|---|---|---|---|---|---|
| 26 | Ulls de corall | db | 0.15 | 0.37 | 0.54 | 46 | 0 |
| 20 | Que tot et vagi bé | db | 0.19 | 0.47 | 0.42 | 41 | 0 |
| 22 | Som foc | db | 0.22 | 0.44 | 0.43 | 39 | 0 |
| 27 | Una lluna a l'aigua | db | 0.29 | 0.47 | 0.38 | 39 | 0 |
| 40 | Por el camino | db | 0.34 | 0.71 | 0.31 | 30 | 0 |
| 47 | Les merdes | db | 0.39 | 0.74 | 0.83 | 22 | 0 |
| 21 | Si sabessis | db | 0.49 | 0.38 | 0.34 | 16 | 0 |
| 85 | Sexy | db | 0.50 | 0.52 | 0.83 | 21 | 0 |
| 18 | Quan cau el sol | db | 0.54 | 0.33 | 0.33 | 14 | 0 |
| 68 | Com està el pati | db | 0.64 | 0.46 | 0.42 | 18 | 0 |
| 25 | Tanca els ulls | db | 0.75 | 0.28 | 0.30 | 10 | 0 |
