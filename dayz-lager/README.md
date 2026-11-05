# Project Blackout – Lager-Modelle für DayZ

Zwei Lager in Paletten-Größe, jeweils mit eigener Form und eigenem Textursatz:

| Modell | Datei-Basis | Maße (B × T × H) | Punkte | Dreiecke |
| ------ | ----------- | ---------------- | ------ | -------- |
| Bretterlager (Holz-Kragarmregal mit Wellblechdach) | `bp_bretterlager` | ca. 1,80 × 1,21 × 1,54 m | 3.464 | 3.400 |
| Blechlager (Stahl-Vertikalregal mit Fächern) | `bp_blechlager` | ca. 1,34 × 0,87 × 1,31 m | 1.596 | 2.200 |

Beide liegen weit unter dem Limit von 30.000 Vertices. Gezählt sind die Punkte (so wie Blender und
Object Builder sie zeigen). Die Spalte „render_verts“ in `stats.json` zählt zusätzlich jede UV-Naht
und jede harte Kante als eigenen Vertex. Auch dieser Wert bleibt unter 30.000.

Die Lager sind leer. Bretter und Bleche sind nicht modelliert.

## Inhalt pro Modell

```
bp_bretterlager/
  bp_bretterlager.fbx     Modell (Y-up, Meter) – für Object Builder / Blender
  bp_bretterlager.obj/.mtl  dasselbe als OBJ
  bp_bretterlager.blend   Blender-Quelldatei (Material mit Vorschau der Texturen)
  data/
    bp_bretterlager_co.png    Farbe (Diffuse)
    bp_bretterlager_nohq.png  Normal Map
    bp_bretterlager_smdi.png  Specular/Gloss (R = weiß, G = Specular, B = Glossiness)
    bp_bretterlager.rvmat     Material (Super-Shader)
  preview_1.png, preview_2.png  Renderings
  stats.json              Vertex-/Dreieckszahlen
```

Jede Datei enthält zwei Objekte:

- `…_LOD0`: das sichtbare Modell, ein Material, eine UV-Map. Alles liegt auf **einem** 2048×2048-Atlas.
  Beim Bretterlager sind das rund 490 Pixel pro Meter, beim Blechlager rund 780.
- `…_Geometry`: einfache, geschlossene Quader. Jeder ist konvex und kann als Komponente für das
  Geometry-LOD dienen, ebenso für View- und Fire-Geometry.

Ursprung: Mitte der Grundfläche auf Bodenhöhe. Die offene Vorderseite zeigt in Blender nach −Y.

## Texturen nach PAA umwandeln

1. Mit **ImageToPAA** oder **TexView 2** aus den DayZ Tools jede PNG in `.paa` umwandeln.
   Der Dateiname bestimmt das Format, also die Endungen `_co`, `_nohq` und `_smdi` nicht ändern.
2. In der `.rvmat` stehen die Pfade als `BP_Lager\bretterlager\data\…` bzw. `BP_Lager\blechlager\data\…`.
   Passe sie an deine Ordnerstruktur auf `P:\` an.

Die Normal Map ist im **OpenGL-Format (Y+)**, also so, wie Blender sie erwartet. Sehen Dellen und
Kanten im Spiel „verkehrt herum“ beleuchtet aus, den Grünkanal der `_nohq.png` invertieren und neu konvertieren.

## In Object Builder übernehmen (Kurzfassung)

1. `…_LOD0` importieren (FBX) oder in Blender mit dem Arma-3-Object-Builder-Addon als P3D exportieren.
2. Allen Flächen `…_co.paa` als Textur und die `.rvmat` als Material zuweisen.
3. `…_Geometry` in das Geometry-LOD legen, Masse vergeben und `autocenter = 0` setzen.
   Für View- und Fire-Geometry dasselbe Objekt kopieren.

## Was die Texturen zeigen

- **Bretterlager:** Kiefernholz, sägerau und leicht verwittert, mit Jahresringen, Ästen, Sägespuren,
  Rissen und Schmutz am Boden. Dazu verzinktes Wellblech mit Weißrost und Rostpunkten,
  verzinkte Nagelplatten und Schrauben sowie ein lackiertes Holzschild „PLANKS“.
- **Blechlager:** Stahl, lackiert in Enzianblau (RAL 5010). Der Lack ist an den Rohrkanten
  abgeplatzt, mit Grundierung, Rost, Kratzern und Rostläufern. Der Unterbau ist anthrazit,
  die Auflagen sind aus Palettenholz. Gelb-schwarze Warnmarkierung, verzinkte Ringösen
  und ein Blechschild „METAL SHEETS“.

Alle Texturen sind prozedural erzeugt. Fremde Fotos oder lizenzpflichtiges Material stecken nicht drin.
