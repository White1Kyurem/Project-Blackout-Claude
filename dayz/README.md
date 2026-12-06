# Event-Billboard für DayZ – „David's Deathmatch“

Eine doppelseitige Werbetafel als DayZ-Mod (`PB_EventBillboard`), mit dem Event-Plakat auf beiden Seiten.
Gedacht zum Aufstellen am Spawn des Events.

![Vorschau Vorderseite](preview/preview_front.jpg)

| Rückseite | Strahler im Detail |
| --- | --- |
| ![Rückseite](preview/preview_back.jpg) | ![Detail](preview/preview_closeup.jpg) |

*(Vorschau-Render aus dem fertigen P3D-Modell; die grüne Kapsel ist ein 1,8 m großer Spieler zum Größenvergleich.)*

## Das Modell

| | |
| --- | --- |
| Plakat | 8,0 × 4,5 m (16:9), **beidseitig** |
| Plakat-Unterkante | 3,0 m über dem Boden |
| Gesamtmaße | ca. 8,5 m breit, 8,1 m hoch (mit Strahlern) |
| Aufbau | Stahlrahmen mit Regenkappe, 2 Stahlbeine mit X-Verstrebung, Betonfundamente, 3 Strahler pro Seite |
| Nullpunkt | Boden, Mitte zwischen den Beinen (`autocenter = 0`) |
| Kollision | Spieler und Fahrzeuge prallen ab, Kugeln bleiben stecken |
| Klasse | `PB_Billboard_DavidsDeathmatch` |

LODs im P3D: `1.0` (sichtbares Modell, 160 Flächen), `Shadow Volume`, `Geometry` (2 860 kg, Komponenten),
`View Geometry` und `Fire Geometry`. Die Plakatflächen sind Hidden Selections (`poster_front`, `poster_back`),
deshalb lässt sich die Tafel für spätere Events nur über die `config.cpp` neu bekleben.

## Dateien

```
dayz/
├── PB_EventBillboard/              ← die Mod (kommt nach P:\PB_EventBillboard)
│   ├── config.cpp                  Klassen PB_Billboard_Base und PB_Billboard_DavidsDeathmatch
│   └── data/
│       ├── pb_billboard.p3d        3D-Modell (MLOD, mit Object Builder zu öffnen)
│       ├── model.cfg               Hidden Selections für die Plakate
│       ├── dd_poster_co.paa        Plakat-Textur 2048 × 1024
│       ├── pb_billboard_metal_co.paa
│       ├── pb_billboard_concrete_co.paa
│       └── *.rvmat                 Materialien (Plakat, Stahl, Beton)
├── server/pb_event_billboard.json  Beispiel zum Platzieren über cfggameplay.json
├── source/                         Originalbild und alle Texturen als PNG
├── preview/                        Vorschaubilder und das Modell als OBJ (für Blender)
├── build/@PB_EventBillboard/       fertig gepackte Mod (PBO, noch unsigniert)
└── tools/                          build_billboard.py (Modell, Texturen), pack_pbo.py (PBO)
```

## Fertige PBO (ohne DayZ Tools)

Unter `build/@PB_EventBillboard/` liegt die Mod schon fertig gepackt:

```
@PB_EventBillboard\
├── addons\PB_EventBillboard.pbo   (Prefix PB_EventBillboard)
├── keys\                          ← hier kommt euer .bikey rein
└── mod.cpp
```

Die PBO enthält die Dateien unverändert: `config.cpp` als Text, das Modell nicht binarisiert. DayZ lädt
beides, der Addon Builder (Schritt 1) macht daraus nur kleinere, schneller ladende Dateien.
Neu packen nach Änderungen: `python3 dayz/tools/pack_pbo.py`.

**Signieren:** In den DayZ Tools mit *DS Utils* die PBO mit eurem `.biprivatekey` signieren (oder
`DSSignFile.exe euer.biprivatekey PB_EventBillboard.pbo`). Die `.bisign` landet neben der PBO in `addons\`,
den `.bikey` legt ihr in `keys\` und in den `keys`-Ordner des Servers. Danach weiter bei Schritt 2.

Die Warnungen „Unresolved required addon DZ_Data“ und „Unresolved texture reference
DZ\data\data\env_land_co.paa“ sind normal: Beides sind Dateien aus dem Hauptspiel, die ein Prüf-Tool ohne
die DayZ-Spieldaten nicht findet. Im Spiel sind sie vorhanden.

## 1. Mod packen (DayZ Tools)

1. **DayZ Tools** starten und das P-Laufwerk einhängen (*Workdrive → Mount*).
2. Den Ordner `PB_EventBillboard` nach `P:\PB_EventBillboard` kopieren.
3. Optional: `P:\PB_EventBillboard\data\pb_billboard.p3d` in **Object Builder** öffnen und anschauen.
4. **Addon Builder** öffnen:
   - *Addon source directory*: `P:\PB_EventBillboard`
   - *Destination directory*: z. B. `C:\DayZMods\@PB_EventBillboard\addons`
   - *Options*: **Addon prefix** = `PB_EventBillboard`, **Binarize** an
   - **Sign output PBO** mit eurem Private Key anhaken (falls ihr noch keinen habt: in DayZ Tools mit
     *DS Utils* einmal ein Schlüsselpaar erstellen)
   - **Pack** klicken.
5. Den passenden `.bikey` nach `C:\DayZMods\@PB_EventBillboard\keys` legen.

## 2. Auf den Server und zu den Spielern

- **Server**: `@PB_EventBillboard` in den Serverordner, im Startparameter ergänzen
  (`-mod=...;@PB_EventBillboard`) und den `.bikey` in den `keys`-Ordner des Servers legen.
- **Spieler** brauchen die Mod ebenfalls, sonst sehen sie die Tafel nicht. Am einfachsten über den
  Steam Workshop hochladen (DayZ Tools → *Publisher*) oder in euer bestehendes Server-Modpack aufnehmen.
- Tipp: Auf der Website in `assets/js/config.js` unter `mods` eintragen, dann steht die Mod auch auf der
  Join- und Server-Seite.

## 3. Am Event-Spawn platzieren

**Variante A – DayZ Editor (Mod):** Mit geladener Mod nach `PB_Billboard_DavidsDeathmatch` suchen,
am Spawn platzieren, drehen und wie gewohnt exportieren.

**Variante B – cfggameplay.json (ohne Scripting):**

1. In der `serverDZ.cfg`: `enableCfgGameplayFile = 1;`
2. `server/pb_event_billboard.json` nach `mpmissions/<eure Mission>/custom/` kopieren.
3. In der `cfggameplay.json` unter `"WorldsData"` eintragen:
   ```json
   "objectSpawnersArr": ["custom/pb_event_billboard.json"]
   ```
4. In der JSON die Position eintragen:
   - `"pos": [X, Höhe, Z]` – Höhe = Bodenhöhe an der Stelle (zeigt z. B. der DayZ Editor oder euer
     Admin-Tool). Die Fundamente reichen 45 cm in den Boden, leichtes Gefälle ist also kein Problem.
   - `"ypr": [Drehung, 0, 0]` – bei `0` zeigt die Vorderseite nach Norden. Beide Seiten tragen das Plakat.

**Variante C – init.c:**

```c
Object billboard = GetGame().CreateObjectEx("PB_Billboard_DavidsDeathmatch", "X HÖHE Z", ECE_SETUP | ECE_UPDATEPATHGRAPH | ECE_CREATEPHYSICS);
billboard.SetOrientation("0 0 0");
billboard.Update();
```

## 4. Neues Plakat für das nächste Event

Jedes 16:9-Bild funktioniert (es wird auf 2048 × 1024 skaliert und auf der Tafel wieder entzerrt).

```bash
python3 dayz/tools/build_billboard.py --texture-only --poster pfad/zum/bild.png --poster-name naechstes_event
```

Das legt `naechstes_event_co.paa` in `PB_EventBillboard/data/` ab. Danach in der `config.cpp` die
vorbereitete Vorlage `PB_Billboard_NextEvent` einkommentieren, den Pfad anpassen und die Klasse in
`units[]` eintragen. Ohne Python geht es auch: Bild auf 2048 × 1024 bringen, als `name_co.png` speichern
und mit **ImageToPAA** aus den DayZ Tools umwandeln.

Das ganze Modell neu erzeugen (z. B. nach Änderungen an Maßen in `build_billboard.py`):

```bash
python3 dayz/tools/build_billboard.py
```

Benötigt Python 3 mit Pillow und NumPy.

## Falls etwas nicht passt

- **Textur fehlt im Spiel / Addon Builder meldet „Cannot load texture“:** Prüfen, ob der Ordner wirklich
  unter `P:\PB_EventBillboard` liegt und das Addon prefix `PB_EventBillboard` lautet. Notfalls die PNGs
  aus `source/textures/` mit ImageToPAA neu umwandeln und die `.paa` in `data/` ersetzen.
- **Material-Fehler zu `env_land_co.paa`:** In den drei `.rvmat` den Pfad in `Stage7` durch die
  Umgebungstextur aus einer beliebigen Vanilla-`.rvmat` ersetzen.
- **Modell im Editor bearbeiten:** `preview/pb_billboard.obj` lässt sich in Blender importieren; das
  fertige `pb_billboard.p3d` öffnet Object Builder direkt.
