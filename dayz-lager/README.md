# Project Blackout – Lager-Modelle für DayZ

Drei Lager in Paletten-Größe, jeweils mit eigener Form und eigenem Textursatz:

| Modell | Datei-Basis | Maße (B × T × H) | Punkte | Dreiecke |
| ------ | ----------- | ---------------- | ------ | -------- |
| Bretterlager (Holz-Kragarmregal mit Wellblechdach) | `bp_bretterlager` | ca. 1,80 × 1,21 × 1,54 m | 3.464 | 3.400 |
| Blechlager (Stahl-Vertikalregal für 1,1 × 1,1 m Bleche) | `bp_blechlager` | ca. 1,50 × 1,43 × 1,49 m | 1.604 | 2.212 |
| Baumstammlager (Rungenlager auf Bahnschwellen) | `bp_baumstammlager` | ca. 1,51 × 1,50 × 1,33 m (Stämme ragen auf 2,0 m) | 1.028 | 1.776 |

Alle liegen weit unter dem Limit von 30.000 Vertices. Gezählt sind die Punkte (so wie Blender und
Object Builder sie zeigen). Die Spalte „render_verts“ in `stats.json` zählt zusätzlich jede UV-Naht
und jede harte Kante als eigenen Vertex. Auch dieser Wert bleibt unter 30.000.

Die Lager sind leer. Bretter, Bleche und Stämme sind nicht modelliert.

## Blechlager: Platz für 1,1 × 1,1 m Bleche (Proxys)

Das Blechlager ist auf Wellbleche mit **1,10 × 1,10 m** ausgelegt. Die Bleche stehen senkrecht
in den Fächern, parallel zu den Trennrahmen. In Blender liegt die Blechfläche in der Y/Z-Ebene.

| Maß | Wert |
| --- | ---- |
| Fächer | 4, je **0,30 m** lichte Breite |
| Lichte Tiefe (zwischen vorderem und hinterem Rohr) | **1,24 m** → 7 cm Luft je Seite |
| Lichte Höhe (Holzauflage bis Unterkante Querrohr) | **1,195 m** → 9,5 cm Luft über dem Blech |
| Auflage (Oberkante Holzleisten) | z = 0,145 m |
| Proxy-Positionen | 20 (5 pro Fach, 5 cm Abstand), Blech-Mitte bei z = 0,70 m |

Alle 20 Positionen stehen in `bp_blechlager/bp_blechlager_proxy_positionen.csv`, jeweils in Blender-
und in Object-Builder-Koordinaten (dort ist Y oben). Die Bleche stehen 5 mm über der Auflage.

Geprüft habe ich das, indem ich alle Flächen des Regals dicht abgetastet habe. Kein Blech berührt
den Rahmen. Bei 3 cm Wellungstiefe bleiben seitlich mindestens 3,9 cm Luft, bei 5 cm Wellungstiefe
2,9 cm. Nach vorne, hinten und oben ist jedes Fach offen.

In der `.blend` liegen Platzhalter-Bleche in der Collection **„Proxy_Helper_Bleche“**. Sie zeigen
Lage und Ausrichtung und sind nicht im FBX/OBJ. Wie du den Proxy drehen musst, hängt davon ab, wie
dein Blech-P3D selbst ausgerichtet ist. Die Blechfläche muss am Ende senkrecht und parallel zu den
Trennrahmen stehen. `preview_3.png` zeigt das Regal voll beladen.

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
  preview_1.png, preview_2.png  Renderings (Blech- und Baumstammlager zusätzlich preview_3.png: beladen)
  …_proxy_positionen.csv  Blech- und Baumstammlager: Proxy-Positionen
  stats.json              Vertex-/Dreieckszahlen
```

Jede Datei enthält zwei Objekte:

- `…_LOD0`: das sichtbare Modell, ein Material, eine UV-Map. Alles liegt auf **einem** 2048×2048-Atlas.
  Beim Bretterlager sind das rund 490 Pixel pro Meter, beim Blechlager rund 700.
- `…_Geometry`: einfache, geschlossene Quader. Jeder ist konvex und kann als Komponente für das
  Geometry-LOD dienen, ebenso für View- und Fire-Geometry.

Ursprung: Mitte der Grundfläche auf Bodenhöhe. Die offene Vorderseite zeigt in Blender nach −Y.

## Texturen nach PAA umwandeln

1. Mit **ImageToPAA** oder **TexView 2** aus den DayZ Tools jede PNG in `.paa` umwandeln.
   Der Dateiname bestimmt das Format, also die Endungen `_co`, `_nohq` und `_smdi` nicht ändern.
2. In der `.rvmat` stehen die Pfade als `BP_Lager\<lagername>\data\…`, also z. B. `BP_Lager\baumstammlager\data\…`.
   Passe sie an deine Ordnerstruktur auf `P:\` an.

Die Normal Map ist im **OpenGL-Format (Y+)**, also so, wie Blender sie erwartet. Sehen Dellen und
Kanten im Spiel „verkehrt herum“ beleuchtet aus, den Grünkanal der `_nohq.png` invertieren und neu konvertieren.

## Baumstammlager: Platz für Stämme (Proxys)

Für den DayZ-Holzstamm (Wooden Log) habe ich online keine Maße in Metern gefunden. Bekannt sind
nur die Inventargröße 3×11 und 20 kg. Das Lager ist deshalb auf eine **Annahme mit Reserve**
ausgelegt: Stämme bis **2,0 m Länge und Ø 0,30 m**. Die Stämme liegen quer über beiden Trägern,
ihre Achse zeigt entlang X (in Blender).

| Maß | Wert |
| --- | ---- |
| Lichte Breite zwischen den Rungen | **1,04 m** |
| Auflage (Oberkante Eichenleisten) | z = 0,29 m |
| Proxy-Positionen | 8, in drei Lagen 3-2-3 (Abstand der Mittelpunkte 0,33 m) |
| Rungen-Oberkante | z = 1,30 m, also 13 cm über der obersten Lage |

Die Positionen stehen in `bp_baumstammlager/bp_baumstammlager_proxy_positionen.csv`. Auch hier habe
ich alle Flächen dicht abgetastet. Kein Stamm berührt den Rahmen. Zu den Rungen bleiben seitlich
4 cm Luft, zwischen den Stämmen 3 cm. Unten liegen sie 5 mm über der Auflage. Ist der echte Stamm
dicker, länger oder kürzer, gib mir die Maße. Alles ist im Skript als Parameter angelegt und
schnell angepasst.

In der `.blend` liegen Platzhalter-Stämme in der Collection **„Proxy_Helper_Staemme“**. Sie sind nicht
im FBX/OBJ. `preview_3.png` zeigt das Lager voll beladen.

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
- **Baumstammlager:** alte, teergetränkte Bahnschwellen mit Längsrissen. Darauf Stahlträger und
  Rungen in verwittertem Rostrot, mit Kantenabplatzungen und Rost. Dazu Eichen-Auflageleisten,
  eine rostige Kette und ein Holzschild „LOGS“.

Alle Texturen sind prozedural erzeugt. Fremde Fotos oder lizenzpflichtiges Material stecken nicht drin.
