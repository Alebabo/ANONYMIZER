# Label-Anleitung (deutsche Texte, Named Entities)

Markiere in jedem Text alle Vorkommen dieser fünf Typen. Nichts anderes markieren.

| Label | Was | Beispiele | NICHT |
|---|---|---|---|
| PER | Namen natürlicher Personen (Vorname und/oder Nachname, auch nur Nachname) | "Angela Merkel", "Müller" (wenn eine Person gemeint ist), "Andre Wilk" | Anrede/Titel/Funktion gehören NICHT dazu: aus "Herr Dr. Hans Meier" nur "Hans Meier"; aus "Abg. Petra Pau (DIE LINKE)" nur "Petra Pau". Rollen ohne Namen ("der Kläger", "die Ministerin") nicht markieren |
| ORG | Private Organisationen: Firmen (mit oder ohne Rechtsform), Banken, Versicherungen, Vereine, Verbände, Gewerkschaften, Parteien, Stiftungen, Medien, Marken als Firma | "Siemens AG", "Deutsche Bank", "ADAC", "SPD", "Bündnis 90/Die Grünen", "Bäckerei Schmidt" | Behörden, Gerichte, Parlamente, Ministerien, Kommunen, öffentliche Unis/Kliniken, Krankenkassen, EU-Organe sind PUB, nicht ORG |
| PUB | Öffentliche Stellen | "Bundestag", "Bundesministerium der Finanzen", "Amtsgericht Köln", "Stadt Bremen", "AOK Bremen/Bremerhaven", "Europäische Kommission", "Universität Hamburg", "Bundeswehr" | |
| LOC | Orte: Staaten, Bundesländer, Städte, Gemeinden, Regionen, Landschaften, Flüsse, Gebirge | "Deutschland", "Bayern", "Bremerhaven", "Ruhrgebiet", "Rhein" | Ein Ort als Teil eines Namens gehört zum Namen: "Stadt Bremen" ist komplett PUB, "Sparkasse Köln" komplett ORG. Straßen/Hausnummern/PLZ sind ADDR |
| ADDR | Postanschriften und Teile davon: Straße mit Hausnummer, Postfach, Postleitzahl | "Bürgermeister-Smidt-Straße 95", "28195", "Postfach 1234" | |

Regeln:
- Exakt so schreiben, wie es im Text steht (gleiche Schreibweise, gleiche Leerzeichen, Bindestriche, Groß-/Kleinschreibung), sonst wird es nicht gefunden.
- Jede verschiedene Zeichenkette nur einmal angeben; sie gilt für alle Vorkommen im Text.
- Die längste vollständige Bezeichnung nehmen: "Deutsche Bahn AG", nicht "Deutsche Bahn" und "AG" getrennt.
- Adjektive ("deutsche", "bayerisch") sind keine Orte. Gesetze, Produkte ohne Firmenbezug, Ereignisse, Werke: nicht markieren.
- Im Zweifel zwischen ORG und PUB: Ist es staatlich/öffentlich-rechtlich? Dann PUB.
- Im Zweifel ob überhaupt: weglassen.
