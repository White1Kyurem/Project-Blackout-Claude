# VBI_SmallSafe – kleiner Stahlsafe für Void's Base Items

Platzierbarer Safe für Regal oder Tisch: gebrauchter Stahlkorpus mit anthrazitfarbener Pulverbeschichtung (RAL 7016), Drehgriff, kompaktem Tastenfeld und vollständig modelliertem und texturiertem Innenraum. Das Modell, die UVs, die Texturen und alle Exporte werden reproduzierbar aus den Skripten in `scripts/` erzeugt (Blender 5.3, Hintergrundmodus).

![geschlossen](preview/VBI_SmallSafe_closed.png)
![offen](preview/VBI_SmallSafe_open.png)

## Dateien

| Datei | Inhalt |
|---|---|
| `blender/VBI_SmallSafe.blend` | Bearbeitbare Szene: Korpus, Tür, Griff, Kollision, Achsen-Helfer, PBR-Material, Demo-Animation (Frames 1–60) |
| `fbx/VBI_SmallSafe.fbx` | FBX-Export (Tür geschlossen, ohne Animation, Texturen relativ verknüpft) |
| `textures/VBI_SmallSafe_BaseColor.png` | 2048², sRGB |
| `textures/VBI_SmallSafe_Normal.png` | 2048², Tangent Space, OpenGL (+Y) |
| `textures/VBI_SmallSafe_Roughness.png` | 2048², linear |
| `textures/VBI_SmallSafe_Metallic.png` | 2048², linear |
| `textures/VBI_SmallSafe_AO.png` | 2048², linear |
| `preview/VBI_SmallSafe_closed.png`, `preview/VBI_SmallSafe_open.png` | Vorschau Tür geschlossen / offen (105°) |
| `preview/VBI_SmallSafe_detail_interior.png`, `preview/VBI_SmallSafe_detail_handle.png` | Nahaufnahmen Innenraum und Griff/Tastenfeld |
| `preview/VBI_SmallSafe_uv_layout.png` | Gemeinsames UV-Layout |
| `dayz/vbi_smallsafe/vbi_smallsafe.p3d` | MLOD-p3d für Object Builder / Addon Builder |
| `dayz/vbi_smallsafe/model.cfg` | Skelett und Animationen (Tür, Griff) |
| `dayz/vbi_smallsafe/config_example.cpp` | Modellbezogene Config-Einträge als Vorlage |
| `dayz/vbi_smallsafe/data/*.paa` | `_co`, `_nohq`, `_smdi`, `_as`, `_damage_mc`, `_destruct_mc` |
| `dayz/vbi_smallsafe/data/*.rvmat` | Materialien normal, damage, destruct |
| `dayz/texture_sources/*.png` | Dieselben DayZ-Maps als PNG (Quelle für ImageToPAA oder Nachbearbeitung) |
| `scripts/` | Komplette Erzeugungskette, siehe unten |

## Modell

- **Grösse:** 45 × 40 × 38 cm (B × T × H), metrisch (1 Einheit = 1 m).
- **Ursprung:** Mitte der Unterseite. Die Unterseite ist eine einzige ebene Fläche auf z = 0, daher steht der Safe bündig auf jeder Fläche.
- **Teile (separate Objekte):**
  - `SmallSafe_Body`: Korpus mit Laibung, Innenraum, Filzboden, Regalboden, Scharnierhälften.
  - `SmallSafe_Door`: Ursprung auf der Scharnierachse (x −0.195, y −0.207, z 0.19); Achse = lokale Z-Achse. Kind-Objekt: Griff.
  - `SmallSafe_Handle`: Ursprung auf der Griffachse (Mitte der Rosette), Achse = lokale Y-Achse.
- **Kollision:** `SmallSafe_Collision_Body` (Quader 45 × 40 × 38 cm, ebene Unter- und Oberseite), `…_Door` und `…_Handle` (je ein Quader, als Kind von Tür bzw. Griff). In Blender nur im Viewport sichtbar.
- **Helfer:** Die Empties `HingeAxis` und `HandleAxis` markieren die Drehachsen.
- **Polygone:** LOD1 hat etwa 1 120 Dreiecke. Kratzer, Abplatzer, Pulverstruktur, Schrauben, Gravuren und Löcher liegen in den Texturen bzw. in der Normal Map.
- **Schliesskante:** Die Scharnierachse liegt 7 mm vor der Tür. Damit die Tür beim Öffnen nicht die Laibung streift, ist der hintere Teil der Schliesskante um 2.5 mm angeschrägt (gestufte Kante wie bei echten Safetüren).

## Texturen

Ein gemeinsames UV-Layout für Korpus, Tür und Griff: 212 Inseln, keine Überlappung, mindestens etwa 16 px Abstand zwischen den Inseln bei 2048², 72.5 % Nutzung. Die Texeldichte ist gewichtet: Tastenfeld, Typenschild und Griff erhalten mehr Auflösung, Unterseite und Rückseite weniger.

Die Maps entstehen aus Bakes (Position, Normale, Kanten- und AO-Masken) und werden in numpy zusammengesetzt. Dabei entstehen:

- Pulverbeschichtung mit Struktur
- abgeriebene Kanten mit freiliegendem Stahl und etwas Rost
- feine Kratzer, besonders rund um den Griff
- Staub und Schmutz in Ecken
- Filzboden und verzinkte Türinnenplatte mit Schrauben
- Gummitasten mit Ziffern, Display, Batteriefach «4 x AA»
- Typenschild «VOID / SECURITY S-45»

## DayZ-Dateien

Der Ordner `dayz/vbi_smallsafe` entspricht einem Addon-Ordner auf P:\. Alle Pfade in p3d, rvmat und Config beginnen mit dem Präfix `vbi_smallsafe\…`. Ein anderes Präfix setzt ihr beim Neu-Erzeugen mit `VBI_PREFIX=…` (siehe unten).

### p3d (MLOD, Version 257)

| LOD | Inhalt |
|---|---|
| Resolution 1 | volles Modell, etwa 1 120 Dreiecke |
| Resolution 2 | reduzierter Bau, etwa 450 Dreiecke (weniger Segmente, ohne Tasten, Riegel, Kleinteile) |
| Resolution 3 | stark reduziert, etwa 260 Dreiecke; Innenraum mit Regalboden bleibt erhalten |
| Geometry | 3 konvexe Komponenten (Korpus, Tür, Griff), `#Mass#` 35 kg (28 / 6.4 / 0.6), `autocenter = 0` |
| Memory | `door_axis` (unten → oben auf der Scharnierlinie), `handle_axis` (Nabe → 2 cm nach vorn), `door_action`, `codelock`, `ce_center`, `ce_radius`, `invView` |
| View Geometry | wie Geometry |
| Fire Geometry | wie Geometry, Material `dz\data\data\penetration\metalplate.rvmat` |

- **Selections in den sichtbaren LODs:** `camo` (alles), `door`, `handle`. Dazu kommen scharfe Kanten und ein UV-Set.
- **UVs in LOD2 und LOD3:** Sie werden aus LOD1 übertragen, damit alle LODs denselben Textursatz nutzen.
- **Dateiformat:** Es entspricht dem, was Arma 3 Object Builder schreibt. Zur Kontrolle wurde die Datei mit dessen Leser wieder eingelesen.

### Materialien und Kanäle

Der Aufbau folgt dem Super-Shader-rvmat aus den BI DayZ-Samples:

| Stage | Textur |
|---|---|
| 1 | `_nohq`: Normal Map, DirectX (Grünkanal gegenüber der Blender-PNG invertiert), DXT5 |
| 2 | DT neutral (`color(0.5,0.5,0.5,1,DT)`) |
| 3 | MC: leer im normalen Material; `_damage_mc` bzw. `_destruct_mc` in den Schadensstufen (RGB = Schadensfarbe, Alpha = Deckung) |
| 4 | `_as`: Ambient Occlusion |
| 5 | `_smdi`: R = 1, G = Spiegelintensität, B = Glanz (1 − Roughness) |
| 6 | Fresnel `(1.4, 0.7)` |
| 7 | `dz\data\data\env_land_co.paa` |

`_co` ist die Base Color. Bei Metallteilen ist sie abgedunkelt, weil DayZ deren Farbe über die Spiegelung erzeugt.

Die PAA-Dateien schreibt `scripts/paa_writer.py`:
- DXT1/DXT5 mit Mipmaps bis 4 × 4, ohne LZO.
- Tags AVGC, MAXC, OFFS, bei Alpha zusätzlich FLAG.
- Geprüft durch Dekodieren mit dem PAA-Leser von Arma 3 Object Builder.

### model.cfg und Config

- **Skelett:** `door` → `handle` (der Griff hängt an der Tür).
- **Tür:** `rotation` um `door_axis`, `angle1 = 1.8326` (105°).
- **Griff:** `rotation` um `handle_axis`, `angle1 = -1.3963` (80°).
- **Quellen:** `door` und `handle` sind `user`-AnimationSources. Im Script öffnet ihr zuerst mit `SetAnimationPhase("handle", 1)` und dann mit `SetAnimationPhase("door", 1)`.
- **`config_example.cpp`:** enthält `model`, `hiddenSelections` `camo`, `AnimationSources` und `healthLevels` mit den drei rvmats. Void's Base Items definiert `VBI_SmallSafe` bereits; übernehmt die Einträge dort, statt eine zweite Klasse anzulegen.

## Prüfungen

Alle Prüfungen liefen auf den fertigen Dateien. Für die DayZ-Daten wurde die p3d dabei neu eingelesen.

| Prüfung | Ergebnis |
|---|---|
| Ebener Stand | Kleinstes z aller Teile = 0.000. Die Unterseite ist eine einzige ebene Fläche (0.175 m², Normale −Z). In der Geometry-LOD ist die Unterseite ebenfalls eine einzige Fläche auf 0. |
| Türdrehung (.blend) | Demo-Animation 0–105° (Griff 80°): keine Durchdringung zwischen Tür/Griff und Korpus. Der Drehpunkt bleibt fest auf der Scharnierachse. |
| Türdrehung (p3d) | Drehung der Selections `door`/`handle` um die Memory-Achsen `door_axis`/`handle_axis`, 0–105° in 0.5°-Schritten: LOD1 und LOD2 ohne Durchdringung. LOD3 hat bei 0° nur flächige Berührung der Scharnierlasche mit der Laibung, keine Durchdringung. Gegenrichtung (nach innen) kollidiert erwartungsgemäss sofort. |
| Innenraum | In den Vorschauen bei offener Tür sind Wände, Regalboden mit Lippe, Filzboden und verzinkte Türinnenplatte mit Schrauben sauber texturiert, ohne Nähte oder verzerrte Inseln. Die Render-Kontrolle der p3d-LODs (nur Farbtextur) zeigt in allen drei LODs korrekt sitzende Texturen. |
| UV-Layout | 212 Inseln, 0 überlappende Pixel, UVs innerhalb 0.004–0.996, Abstand zwischen Inseln mindestens etwa 16 px |
| Texeldichte p3d | Median 17.6 px/cm in LOD1, LOD2 und LOD3 (gleiche Textur). Bei LOD2/3 reichen einige Flächenecken dort, wo LOD1 Fasen hat, um ein paar Pixel in den aufgefüllten Rand. |
| Normalen p3d | Gespeicherte Eckennormalen und Flächenorientierung stimmen in allen LODs überein (Skalarprodukt min. 0.97). Die Datei lässt sich mit dem MLOD-Leser von Arma 3 Object Builder vollständig einlesen. |
| PAA | Alle 6 Dateien mit dem PAA-Leser von Arma 3 Object Builder dekodiert: je 10 Mipmaps (2048² bis 4²), PSNR gegenüber den PNG-Quellen 36–48 dB. `_nohq` entspricht der Normal Map mit invertiertem Grünkanal (Abweichung ≤ 1/255). |
| FBX-Re-Import | Korpus, Tür und Griff mit korrekter Hierarchie (Griff → Tür), Ursprüngen, UVs und Material (Base Color, Roughness, Metallic, Normal). Kollisionsboxen und Achsen-Empties sind enthalten. |

## Offene Schritte für DayZ

1. **Präfix anpassen:** Den Ordner `dayz/vbi_smallsafe` an die Stelle eures Mod-Quellordners auf P:\ legen. Wenn das Präfix nicht `vbi_smallsafe` sein soll, `07_dayz_export.py` mit `VBI_PREFIX=euer\pfad` neu ausführen. Damit werden die Pfade in p3d, rvmat und Config neu gesetzt.
2. **Kontrolle in Object Builder / Buldozer:**
   - Prüfen, dass die Tür nach vorne aufschwingt. Wenn sie in den Korpus dreht, in `model.cfg` das Vorzeichen von `angle1` (Tür) umdrehen.
   - Ebenso die Drehrichtung des Griffs prüfen.
   - Optional die LOD-Distanzen bzw. Auflösungswerte festlegen.
3. **PAA:** Die mitgelieferten .paa sind fertig. Wer lieber BI-Tools nutzt, kann die PNGs in `dayz/texture_sources` mit ImageToPAA oder TexView 2 neu konvertieren:
   - `_co`, `_smdi`, `_as` als DXT1
   - `_nohq`, `_damage_mc`, `_destruct_mc` als DXT5
4. **Binarisieren:** Mit Addon Builder packen (p3d binarisieren, model.cfg und Config einbinden).
5. **rvmat-Werte im Spiel abgleichen:** `specularPower`, Fresnel und die Stärke der `_smdi`-Map bei eurer Spielbeleuchtung feinjustieren.
6. **Script- und Code-Lock-Anbindung:**
   - Öffnen und Schliessen über `SetAnimationPhase`.
   - Die Position des Schlosses (Room Service, Expansion, LBmaster, `DigitalCodeLock`) an den vorhandenen VBI-Slot anpassen.
   - Der Memory-Punkt `codelock` sitzt auf dem Tastenfeld.

## Neu erzeugen

Voraussetzung ist Python mit dem `bpy`-Modul:

```bash
pip install bpy==5.3.* numpy scipy pillow
```

Danach die ganze Kette ausführen:

```bash
PY=python VBI_SmallSafe/scripts/run_all.sh /tmp/vbi_work
```

Mit einer normalen Blender-Installation laufen die Schritte auch einzeln:

```bash
blender -b -P VBI_SmallSafe/scripts/01_build_model.py -- /tmp/vbi_work
```

| Skript | Schritt |
|---|---|
| `01_build_model.py` | Geometrie; `VBI_LOD=2/3` erzeugt die reduzierten DayZ-LODs |
| `02_uv_layout.py` | gemeinsames UV-Layout; `check_uv.py` prüft Überlappung und Abstände |
| `03_bake_data_maps.py` | Bakes für Position, Normale, Zonen, Kanten und AO |
| `04_compose_textures.py` | Base Color, Roughness, Metallic, AO und Höhenkarte |
| `05_bake_normal.py` | Normal Map (Kantenrundung plus Mikrorelief) |
| `06_finalize_blend_fbx.py` | .blend, FBX, Vorschauen |
| `07_dayz_export.py` | p3d, rvmat, model.cfg, Config-Vorlage, PAA |
