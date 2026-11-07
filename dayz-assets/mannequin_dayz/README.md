# Mannequin – an DayZ-Körperform und Bind-Pose angepasst

Deine Schaufensterpuppe (dasselbe Mesh, dieselben UVs und Texturen wie in `../mannequin/`),
angepasst an das offizielle DayZ-Charakter-Rig (`animation_rig_character.fbx`, Bohemia Interactive,
DayZ-Misc), damit angelegte Kleidung auf der sichtbaren Puppe sitzt.

## Dateien

| Datei | Inhalt |
| --- | --- |
| `Mannequin_DayZ.blend` | Bearbeitbare Datei: Objekt `Mannequin` und getrenntes Objekt `Sockel` |
| `Mannequin_DayZ.fbx` | Export (beide Objekte, getrennt, Meter) |
| `Mannequin_DayZ.obj` + `.mtl` | Alternativer Export |
| `Mannequin_*.png` | Texturen (unverändert übernommen) |
| `fit_report.json` | Gelenkpositionen der Referenz und Messwerte der Anpassung |
| `preview/` | Vorschaubilder, inkl. Überlagerung mit der Referenz (rot) |

Die Datei `Mannequin_DayZ_Referenzcheck.blend` (separat geliefert, nicht im Repository) enthält zusätzlich
den Referenzkörper `Male_body` in Bind-Pose (rot, halbtransparent, nicht renderbar) und Marker an allen
DayZ-Gelenken. Sie dient nur zum Nachprüfen und enthält Bohemia-Material (ADPL-SA).

## Kennzahlen

| | Puppe | Referenz `Male_body` |
| --- | --- | --- |
| Vertices (Blender / Object Builder) | **26.100** (+ 24 Sockel) | – |
| Vertices inkl. UV-Nähten | **27.430** (+ 96 Sockel) | – |
| Dreiecke | 52.188 | – |
| Höhe (Sohle bis Scheitel) | 1,795 m | 1,798 m |
| Spannweite (Fingerspitzen) | 1,402 m | 1,406 m |
| Sohle | z = 0 | z = 0 |

**Passform** (alle 26.100 Punkte geprüft, Innen/Außen per Windungszahl):

- Abstand zur Referenzhaut im Median 2,6 mm innen, bei 95 % aller Punkte mindestens 1,2 mm innen.
- Kein von außen sichtbarer Punkt liegt mehr als 1 mm außerhalb der Referenz.
- Nur zwei von außen nicht sichtbare Innenpunkte liegen 1–3 mm außerhalb.

Die Puppe ist exakt links/rechts-symmetrisch.

## Was angepasst wurde

- **Bind-Pose:** Ausgelesen aus der Ruhepose des importierten Rigs, nicht aus Winkeln nachgebaut.
  Schulter, Ellbogen, Handgelenk, alle Fingerglieder (auch Daumen), Hüfte und Knie der Puppe liegen
  exakt auf den DayZ-Gelenken (Abweichung 0 mm). Die Füße sind über den Fußabdruck ausgerichtet
  (Ferse, Spitze, Breite, Sohle auf dem Boden). Das DayZ-Sprunggelenk sitzt dadurch rund 3 cm höher als
  das der Puppe. Rumpf und Hals sind über die Körperoberfläche angepasst, nicht über die Wirbelgelenke.
  Gemessen an den Gelenken der Puppe:
  - Oberarm in der Frontansicht 40,04°
  - Oberarm räumlich 38,70°
  - Unterarm räumlich 40,08°
  - Ellbogenbeugung 14,65°
- **Körperform:** Die Oberfläche wurde an `Male_body` angepasst, mit Ausnahme des Gesichts.
  Dafür wurde eine Laplace-Oberflächenanpassung verwendet, die die glatte Kunststoffform erhält.
  Die Puppe liegt überall knapp **innerhalb** der Referenzhaut (Median 2,6 mm),
  damit Kleidung nicht durchstößt.
- **Kopf:** Er wurde als Ganzes an den Referenzkopf angelegt. Er nickt 3,3° vor und hat dieselbe
  Größe wie zuvor (Faktor 0,996). Die Gesichtsvorderseite wurde zusätzlich 1 mm als Block zurückgesetzt.
  Augen, Nase und Mund behalten dabei ihre Form; Schädel, Kinn und Hals sind angepasst.
- **Füße:** Die Fußsohlen stehen auf Bodenhöhe 0 der Referenz.
- **Sockel:** Er ist jetzt ein eigenes Objekt unter den Füßen (Oberkante bei 0, Höhe 3 cm).
- **Erhalten:** UVs, Material und Texturen sind unverändert. Die Topologie ist identisch mit der
  bisherigen Puppe.

## Hinweise

- Am Halsansatz hat das Referenzmodell eine Stufe, an der Körper- und Kopfhülle übereinanderliegen.
  Diese Stufe wurde für die Anpassung geglättet.
- Das Ambient Occlusion in der Farbtextur stammt noch aus der T-Pose. Unter den Armen ist es dadurch
  etwas heller als es in der A-Pose wäre. Bei Bedarf kann ich es neu backen.
- DayZ-Scripts, Kleidung, Slots, Proxys und Memory-Points sind nicht enthalten.

## Lizenz

- Mesh, UVs und Texturen: eigene Arbeit auf Basis des MakeHuman-Basismodells (CC0).
- Das DayZ-Rig wurde nur als Messreferenz verwendet und ist in den ausgelieferten Modelldateien nicht
  enthalten. Es steht unter der Arma and DayZ Public License Share Alike (ADPL-SA): nicht kommerziell,
  nur für Arma und DayZ, Namensnennung, Weitergabe unter gleicher Lizenz. Weil die Körperform daran
  angepasst wurde, solltest du diese Bedingungen für den Mod vorsichtshalber ebenfalls einhalten.
