# Fonts d'acords externes (0.1.14, llocs nous a la 0.1.15, revisió a la 0.1.22)

El transcriptor contrasta els acords i les seccions de l'anàlisi amb tabs d'internet, com ja fa amb
la lletra (LRCLIB). Codi a `src/transcriptor/fonts/` i `src/transcriptor/stages/chords_source.py`.

## Flux

1. **Cerca** (`stages/chords_source.obte`, en un fil mentre treballen els models). Es busca la cançó
   per títol i artista a cada lloc (`fonts/llocs/*.py`) i se'n baixen les versions que hi quadren.
   El resultat es desa a la cache (`chords_source.json`) i viatja dins les dades crues (`paquet.py`,
   camp `fonts`), així que una feina `update` no torna a baixar res.

   | Lloc | Cerca | Tab | Notes |
   |---|---|---|---|
   | Ultimate Guitar | navegador | navegador | Cloudflare; fins a 3 versions, amb valoració i vots |
   | Cifra Club | API del cercador (`solr.sscdn.co`) | navegador | Akamai; una versió |
   | E-Chords | pàgina de l'artista | navegador | Cloudflare a les tabs; fins a 2 versions |
   | LaCuerda | `busca.php` + pàgina de la cançó | HTTP | versions; sense valoració a l'HTML |
   | AcordesWeb | `buscar.php` | HTTP | fins a 2 versions |
   | GuitarTuna | llistat d'artistes per lletra → pàgina de l'artista | HTTP | només artistes de la primera pàgina |
   | acordscatala | pàgina de l'artista | HTTP | només artistes catalans (l'idioma de la cançó no compta) |

   El navegador és l'Edge o el Chrome del sistema sense finestra, controlat per DevTools
   (`fonts/navegador.py`). S'engega amb el seu User-Agent sense "Headless" (Akamai rebutja
   "HeadlessChrome" i Cloudflare no passa si es canvia per pestanya). Els dominis diferents van en
   paral·lel; dins un domini, una pàgina cada 2 s. Sense navegador, aquests tres llocs se salten.

   Les URL afegides a mà a l'admin es baixen sempre; les descartades, mai. Si el content de la BD
   l'ha escrit una persona, també és una font («bd»).
2. **Format comú** (`fonts/normalitza.py`). Cada pàgina es converteix al format `content` del
   canconer. Es normalitzen els acords (solfeig, bemolls, sufixos, baixos) i les seccions
   (sinònims en català, castellà, anglès i portuguès), i es despleguen les repeticions: `x2`, seccions
   citades sense contingut, i estrofes sense acords que hereten els de l'anterior. Dins d'una secció,
   les línies de lletra sense acords repeteixen el cicle de les línies amb acords d'abans fins a la
   propera que en tingui (moltes tabs, i acordscatala sempre, només escriuen les primeres). Tots els
   acords copiats van marcats com a heretats. Desactivat per defecte (`normalitza.OMPLE_LINIES`): al
   banc de referència hi posava acords que no hi són. "Intro: Am F C G" dins el text obre una secció Intro.

   Seccions sense nom («?»): acordscatala només marca les tornades (negreta), i la resta de blocs
   són «?». A LaCuerda, AcordesWeb i E-Chords, qui transcriu només marca algunes seccions: un bloc
   sense etiqueta després d'una línia en blanc també és «?» (cal tornar a baixar la tab: el content
   desat no guarda les línies en blanc).
3. **Alineació amb l'àudio** (`fonts/alinea.py`). La lletra de la tab s'aparella amb les paraules de
   l'anàlisi, i cada acord s'ancora a la seva síl·laba. Una programació dinàmica sobre les pulsacions
   decideix on comença exactament cada acord. Un acord escrit sobre una síl·laba aparellada no es
   pot saltar i l'àudio només en decideix la posició (fins a 4 pulsacions després de l'àncora,
   l'emissió té un terra): la tab diu el que diu encara que l'àudio no hi estigui d'acord, i ho
   decideix el consens. Els acords heretats o sense àncora sí que es poden saltar. Un acord d'entrada
   abans de la primera paraula (amb un altre acord abans de la paraula) no té àncora.
4. **Consens** (`fonts/consens.py`). Cada tab vota a cada pulsació amb un pes:

   pes = prior del lloc × vots × encaix amb l'àudio × encaix local × àncora

   Les còpies (mateixes línies amb els acords a les mateixes columnes) voten com una sola font. Els
   vots se sumen a les log-probabilitats de BTC i es torna a passar el Viterbi per compàs. Una sola
   font no tomba un àudio molt segur (el reforç quan diversos grups voten el mateix acord,
   `BO_ACORD`, és a 0: al banc de referència empitjorava). On les fonts canvien d'acord dins d'un
   compàs (`suport_tall`, ple a partir d'1,5 de pes, és a dir, més d'una font), el Viterbi rebaixa
   el cost dels patrons que hi tallen (1+1+2, temps solts…), així els compassos amb diversos acords
   que escriuen les tabs no es simplifiquen. Finalment s'adopta la grafia de les fonts (G/B, Cadd9) on la sostenen.
5. **Seccions** (`fonts/seccions.py`). Cada tab vota on comença cada secció i de quin tipus és, i
   `structure.detecta` vota com una font més. Les seccions «?» no voten el nom, i entre dues
   seccions sense tipus la tab s'absté del tall: només les fronteres amb una secció amb nom són
   fiables. Després `postprocess/seccions.quadra` quadra les fronteres amb el compàs com abans.

Sense cap tab vàlida, el resultat és exactament el de l'àudio sol.

## Sortida

- `SongAnalysis.chord_sources`: les tabs trobades, amb `site`, `url`, `rating`, `votes`, `manual`,
  `fit` (fracció d'acords que l'àudio admet), `matched` (lletra aparellada), `weight` (0 =
  descartada), `group` (còpies) i `used`. Al format compacte és opcional.
- `stats.checks.chords`: `trobades`, `valides`, `grups`, `confirmats`, `substituits`, `afegits`,
  `trets`, `canvis_inici`, `linies_seccio_canviada`.
- A cada acord, `raw` és l'etiqueta de BTC i `label` la grafia final.

## Camps nous de la feina (`claim`)

- `chord_source_urls`: URL afegides a mà.
- `chord_source_blocked`: URL descartades.
- `song_content_human`: el content de la cançó no és el que va escriure el transcriptor.

## Eines

- `tools/revisa_fonts.py --banc [N]`: cobertura i concordança de les tabs amb la BD i amb l'anàlisi,
  sense tocar cap resultat. `tools/revisa_fonts.py <id>` dona el detall d'una cançó.
- `tools/compara_bench.py <abans> <després>`: compara dues execucions de `tx bench`.
- `Config.fonts_acords = False` desactiva tot el sistema.
