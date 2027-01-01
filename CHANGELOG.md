# Änderungen

## 1.26.0
- Frühere Gespräche: In der Leiste unter „Gespräche“ stehen alle bisherigen Unterhaltungen mit Titel und Datum. Ein Klick öffnet ein Gespräch wieder und du redest einfach weiter – mit Suche, Umbenennen und Löschen
- Jedes Stimmprofil sieht nur seine eigenen Gespräche; Gast, Boxen und Twitch-Chat werden nie gespeichert. Alles bleibt lokal, nur Text
- Speichern abschaltbar, automatisch löschen nach 30 Tagen, 90 Tagen oder einem Jahr; die Datenschutz-Übersicht zeigt die gespeicherten Gespräche

## 1.25.0
- Neues Design im HUD-Stil: Leiste links (Chat, Gedächtnis, Skills, Datenschutz, Einstellungen), Gespräch mit Sprechblasen in der Mitte, rechts ein HUD-Ring, der zeigt, ob Jarvis zuhört, denkt oder spricht – dazu Lauschen, Charakter und Humor an einem Platz
- Updates zeigen ein kleines HUD-Fenster: Der Außenring füllt sich mit dem Fortschritt, darunter die Schritte Laden, Prüfen, Installieren, Neustart
- Installer im neuen Look: dunkles Fenster mit eigenem Jarvis-Bild und neuen Begrüßungstexten
- Flüssiger: Der Ring bewegt sich nur, wenn etwas passiert, und pausiert im ausgeblendeten Fenster

## 1.24.0
- Lokale KI: Jarvis bietet nur noch unzensierte Modelle an (abliterated von huihui_ai – das Ablehnen ist entfernt, Wissen und Werkzeug-Aufrufe bleiben). 15 Modelle von 2 GB bis 81 GB (darunter Qwen 3.8 27B Uncensored von AtomicChat), alle auswählbar
- Modell auf dem Mac und Reserve-Modell auf diesem PC wählst du jetzt aus einer Liste; als Reserve nimmt Jarvis von selbst nur unzensierte Modelle (ein selbst eingetragenes Modell gilt weiter)

## 1.23.0
- Gedächtnis importieren: Im Gedächtnis-Fenster „Aus anderer KI importieren“ – den Export-Prompt in ChatGPT, Claude oder Gemini einfügen und die Antwort hier einfügen, oder eine Export-Datei laden (Text, Markdown, JSON oder ZIP). Vorschau mit Haken und Kategorien, auf Wunsch von der KI aufgeräumt. Passwörter, Konto-, Karten- und Ausweisnummern werden nie übernommen, Sensibles ist abgewählt
- „Für lokale KI ausgeben“: Das Gedächtnis als Ollama-Modelfile, damit eine lokale KI es auch außerhalb von Jarvis kennt

## 1.22.0
- Volle Freigabe (Einstellungen → System): Kann Jarvis einen Teil einer Aufgabe nicht, lernt er es selbst – neuer Skill oder notfalls Kern-Umbau –, testet es, schaltet es ohne Rückfrage ein und macht die Aufgabe weiter (höchstens 3 Ausbauten pro Aufgabe, nur für das Hauptprofil)
- Einschalten nur durch dich mit dem Bestätigungswort „VOLLE FREIGABE“. Jarvis kann die Einstellung nie selbst einschalten, ausschalten oder umprogrammieren – weder per Skill, Befehl, Maus noch Kern-Umbau
- Leerlauf-Ausbau: Nach 20 Minuten ohne Eingabe sucht sich Jarvis selbst eine Verbesserung und baut sie ein (höchstens stündlich, ohne Ansage, mit Verlauf). Nur mit lokaler KI oder mit Tageslimit – dann auch mit Claude, ChatGPT oder Gemini
- Sicherheitsabfragen für riskante Aktionen, Backups und Diagnose beim Kern-Umbau bleiben immer
- Skills vorladen: Eingeschaltete Skills startet Jarvis beim Start selbst – du musst sie nicht mehr per Befehl anwerfen. Neue Skills können dafür `beim_start` mitbringen; bei älteren wählst du im Skills-Menü unter „Beim Start ausführen“, was gestartet wird

## 1.21.1
- Kern-Umbau: Der Selbsttest läuft jetzt mit Standard-Einstellungen. Eigene Einstellungen (z. B. Twitch „alle dürfen fragen“ oder Abklingzeit 0) ließen ihn sonst beim Punkt „Stream (Twitch, OBS)“ scheitern, und jeder Umbau wurde abgebrochen

## 1.21.0
- Kern-Umbau nur noch mit eingelesenem Quellcode: Einstellungen → System → „Quellcode einlesen“ (ZIP oder Ordner, passend zur Version). Jarvis lädt seinen Quellcode nie selbst herunter – ohne Quellcode gibt es nur Skills
- Neuer Sicherungsablauf: vor dem Umbau „Quellcode_backup“, vor dem Neustart „Quellcode_start_backup“, nach dem Neustart eine Diagnose (kompletter Selbsttest). Klappt sie, wird das Start-Backup zum neuen Backup; sonst stellt Jarvis den letzten funktionierenden Stand wieder her

## 1.20.0
- Kern-Umbau: Mit Freigabe (Einstellungen → System → „Jarvis darf seinen eigenen Quellcode ändern“) baut Jarvis auf Wunsch seinen eigenen Programmcode um – nur auf diesem PC, nichts geht auf GitHub
- Jede Änderung muss den kompletten Selbsttest bestehen, dann startet Jarvis mit dem neuen Kern neu; startet er zweimal nicht sauber, schaltet Jarvis ihn selbst ab
- „Original wiederherstellen“ schaltet alle eigenen Änderungen jederzeit ab; Updater, Wächter und Sicherung bleiben geschützt

## 1.19.0
- Coding-Modell (Einstellungen → KI): Programmier-Fragen beantwortet ein eigenes Modell – z. B. Claude über dein Abo (Claude Code) oder Gemini über die Antigravity CLI – alles andere das normale Modell. Kurze Nachfragen bleiben dabei, auch Skills baut Jarvis damit
- Bei Limit automatisch wechseln: Ist z. B. das kostenlose Gemini-Kontingent aufgebraucht, antwortet Jarvis automatisch über Claude-Abo, ChatGPT-Abo oder Ollama – bis das Limit wieder frei ist. Mit lokaler KI ist das nicht nötig

## 1.18.2
- Lokale Jarvis-Stimme: „Einrichten“ erkennt die Grafikkarte und wählt die passende PyTorch-Version (GTX 10xx und ältere: CUDA 12.6, RTX 20xx bis RTX 50xx: CUDA 13 bzw. 12.8) und zeigt vorher an, was erkannt wurde
- Rechengenauigkeit passend zur Karte (ältere Karten rechnen in voller Genauigkeit, weil das dort schneller ist)
- Erneutes Einrichten ersetzt eine unpassende PyTorch-Version, die geladenen Sprachmodelle bleiben

## 1.18.1
- Lokale Jarvis-Stimme: Modell wählbar – „Beste Qualität (1.7B)“ oder „Schneller (0.6B)“ gegen Pausen zwischen den Sätzen; das kleinere Modell wird beim ersten Mal automatisch geladen
- „Zustand“ zeigt, wie lange die Grafikkarte für einen Satz rechnet und wie lang er gesprochen ist

## 1.18.0
- Lokale Jarvis-Stimme – eine eigene, selbst entworfene Stimme (Qwen3-TTS), berechnet auf deiner NVIDIA-Grafikkarte, ohne Internet. Einrichten unter Einstellungen → Sprache → „Jarvis-Stimme lokal (Beta)“ (einmalig ca. 8 bis 12 GB), danach als Stimme „Jarvis lokal“ wählen
- Ohne Vorlage entwirft Jarvis die Stimme beim ersten Start selbst; eine selbst entworfene Vorlage (z. B. vom Mac) kann übernommen werden
- Solange die lokale Stimme noch lädt, spricht Florian

## 1.17.4
- Klang der Stimme (Einstellungen → Sprache): Equalizer einfach (Bass, Mitten, Höhen) oder detailliert (10 Bänder), dazu Raum, KI-Schimmer und Kompressor
- Voreinstellungen „Film-KI (Jarvis-Stil)“, „Film-KI dezent“, „Film-KI im Helm“, „Warm“, „Klar“ und „Funk“ – am besten mit Brian oder Andrew, Sprechtempo -4% und Stimmhöhe -3Hz
- „Stimme testen“ spielt die aktuellen Regler ab, auch ohne Speichern

## 1.17.3
- Kein Einfrieren mehr: Ist die Online-Stimme nicht erreichbar, läuft die Windows-Ersatzstimme jetzt getrennt von Jarvis – die Texteingabe bleibt immer nutzbar (vorher manchmal erst nach einem Neustart)
- Neue Frage tippen, während Jarvis spricht: Er hört auf und beantwortet die neue Frage
- Weniger Ausfälle der Online-Stimme: Sprechtempo und Stimmhöhe werden automatisch richtig geschrieben (z. B. „10“ → „+10%“), „&“ wird als „und“ gesprochen, kurze Netzaussetzer werden einmal wiederholt
- Klappt die Online-Stimme trotzdem nicht, nennt Jarvis den genauen Grund

## 1.17.2
- Bildschirm ansehen bei Vollbild: Spiele und Vollbild-Programme sind nicht mehr nur schwarz – Jarvis nimmt den betroffenen Monitor dann über DirectX auf
- Geschützte Inhalte (z. B. Streaming-Videos mit Kopierschutz) schwärzt Windows absichtlich – Jarvis sagt jetzt, woran es liegt
- Maus kalibrieren (Einstellungen → PC bedienen oder „Kalibriere die Maus“): Jarvis misst mit einem Testbild, wie genau die KI Klickstellen angibt, und gleicht das aus – weniger Fehlklicks

## 1.17.1
- KI auf dem Mac / Ollama: Jarvis nutzt jetzt Ollamas eigene Schnittstelle. Dadurch bekommt das Modell genug Platz für Anweisung und Werkzeuge (vorher konnte z. B. „Programm starten“ abgeschnitten werden), denkt nicht mehr lange nach und bleibt eine Stunde geladen
- Schnellere Antworten, weil Jarvis' Anweisung zwischengespeichert werden kann
- Verständliche Meldung, wenn ein Ollama-Modell nicht geladen ist oder einen Tippfehler hat

## 1.17.0
- KI auf dem Mac: Ollama rechnet auf einem Mac im Heimnetz, Jarvis baut die verschlüsselte Verbindung selbst auf (Einstellungen → KI)
- Fällt der Mac aus, übernimmt automatisch das beste installierte Ollama-Modell auf diesem PC – und danach wieder der Mac

## 1.16.3
- Lokale KI (Ollama): deutlich schnellere Antworten, weil Modelle wie Qwen nicht mehr vor jeder Antwort lange nachdenken
- Lokale KI (Ollama): Jarvis schickt nur noch die Werkzeuge mit, die zur Frage passen, und lädt weitere bei Bedarf nach
- Neues Standardmodell für Ollama: qwen3.5:9b (bestehende Einstellungen bleiben)

## 1.16.2
- Pakete aus mehreren Postfächern: In Einstellungen → Dienste beliebig viele E-Mail-Adressen eintragen (bis zu 6), „Wo ist mein Paket?“ schaut in alle
- Flüssigeres Sprechen: keine längeren Pausen mehr zwischen den Sätzen – die Stimme läuft jetzt durchgehend

## 1.16.1
- Der Humor-Regler lässt sich jetzt in 1er-Schritten einstellen – und hat ein paar versteckte Überraschungen

## 1.16.0
- Spracherkennung wählbar: Google, „lokal klein“ oder „lokal genau“ – lokal verlässt nichts den PC; „PC messen“ schlägt die passende Stufe vor
- Folgefragen ohne Aktivierungswort: Nach einer Rückfrage hört Jarvis ein paar Sekunden weiter zu
- „Wo habe ich … hingelegt?“ – Ablageorte merken und wiederfinden
- Einkaufsliste teilen: als QR-Code oder als Nachricht aufs Handy (über Home Assistant)
- Ersteinrichtung beim ersten Start, Sichern und Wiederherstellen, frühere Version wiederherstellen
- Selbstheilung: Stürzt Jarvis ab oder hängt, startet er von selbst neu
- Datenschutz-Übersicht: was lokal liegt und was ins Internet geht
- Umlaute werden richtig ausgesprochen („läuft“ statt „Lauft“)
- Jarvis spricht satzweise: Der erste Satz kommt schneller, der Rest wird währenddessen vorbereitet
- Natürlicher formuliert: kurze Sätze, gerundete Zahlen, keine Abkürzungen
- Aussprache-Wörterbuch (Einstellungen → Sprache): „geschrieben = gesprochen“, z. B. 1LIVE = Einslaif
- Neu: Beta-Updates (Einstellungen → System), wer neue Funktionen früher testen möchte

## 1.15.0
- Neu: Kochmodus – „Koch mit mir …“, dann „weiter“, „zurück“, „nochmal“, „Welche Zutaten?“, „Wie viel Mehl?“ und „Timer“ für den Schritt
- Neu: „Wo ist mein Paket?“ – liest die Versandmails der letzten 14 Tage (nur lesen, App-Passwort, Einstellungen → Dienste)
- Neu: Nicht stören – feste Ruhezeit oder „Nicht stören für 2 Stunden“; Timer und Wecker klingeln trotzdem
- Routinen nach Uhrzeit: z. B. „Guten Morgen [werktags 6:30]: Radio an; Briefing“
- Neu: Fehlerbericht – „Melde ein Problem“ oder Tray-Menü, ZIP ohne Passwörter und persönliche Daten auf dem Desktop
- Vorbereitet für eigene Jarvis-Boxen (Reiter „Boxen“, standardmäßig aus): Koppeln per Code, Durchsagen, Gegensprechen, Raumbezug, Musik auf Boxen. Von einer Box aus lässt sich der PC nie steuern

## 1.14.1
- Radio und Podcasts spielen jetzt direkt in Jarvis (MP3, OGG, FLAC) – auch ohne Windows Media Player und auf dem gewählten Ausgabegerät
- Sender im AAC-Format laufen weiter über den Windows Media Player, bei der Senderwahl werden MP3-Streams bevorzugt
- Einschlafgeräusche laufen ebenfalls direkt in Jarvis

## 1.14.0
- Neu: Internetradio ohne Konto – „Spiel 1LIVE im Radio“, „Spiel Radio“, „Was läuft gerade?“, eigene Lieblingssender in den Einstellungen
- Neu: Podcasts – „Spiel den Podcast …“ spielt die neueste Folge
- Neu: Einschlafgeräusche (Regen, Meer, Rauschen) und Sleep-Timer – „Spiel Regen für 30 Minuten“, „Mach in 20 Minuten aus“
- Timer mit Namen: „Ofentimer 20 Minuten“, „Wie lange noch beim Ofen?“, „Nudeltimer aus“
- Schnelle Antworten ohne KI: Rechnen, Umrechnen, Währungen, Uhrzeit in anderen Städten, Datum, Kalenderwoche und Feiertage im eigenen Bundesland
- Neu: Routinen – ein Satz startet mehrere Befehle (z. B. „Gute Nacht“), pro Profil, anlegen im Reiter „Alltag“ oder per Sprache
- Mikrofon und Ausgabegerät wählbar (Einstellungen → Sprache), mit „Ausgabe testen“
- Alles Persönliche (Routinen, Sender, Bundesland) bleibt nur auf deinem PC

## 1.13.0
- Neu: eigenes Aktivierungswort ohne Training (Einstellungen → Sprache): einfach eintippen, z. B. „Hey Max“ oder „Computer“. Läuft komplett lokal
- „Wort testen und Empfindlichkeit einstellen“: das Wort dreimal sagen, dann kurz normal reden – Jarvis stellt die Empfindlichkeit selbst ein und warnt vor Fehlauslösern
- Hinweise beim Eintippen (zu kurz, deutsche Laute), das Wort gilt sofort nach dem Speichern
- „Hey Jarvis“ bleibt der Standard, wenn das Feld leer ist

## 1.12.1
- OBS findet Jarvis jetzt bei „Anwendungsaudioaufnahme“: neue Einstellung „Jarvis für OBS in der Taskleiste lassen“ (Reiter Stream). Jarvis wird dann beim Schließen nur minimiert statt ganz ausgeblendet
- Anleitung im Reiter Stream ergänzt (Fensterpriorisierung „Fenster derselben ausführbaren Datei finden“)

## 1.12.0
- Neu: Reiter „Stream“ in den Einstellungen
- OBS-Overlay: das HUD ohne dunklen Hintergrund als Browserquelle (http://127.0.0.1:8765/obs), Jarvis' Stimme über „Anwendungsaudioaufnahme“
- Twitch-Chat: Zuschauer fragen mit „!jarvis …“, Jarvis antwortet gesprochen, im Chat oder beides (einstellbar)
- Einstellbar, wer fragen darf (alle, Abonnenten/VIPs/Mods, nur Mods, nur du), Befehl und Abklingzeiten; höchstens 3 Fragen warten
- Für Zuschauer kann Jarvis nichts steuern und folgt keinen Anweisungen aus dem Chat; Anmeldung bei Twitch per Code, ohne Passwort

## 1.11.0
- Spotify pro Person: Jedes Stimmprofil kann ein eigenes Spotify-Konto verbinden (Einstellungen → Spotify einrichten → „Spotify-Konto für“). Sagt deine Partnerin „Spiel meine Lieblingssongs“, kommen ihre Songs und Playlists – auch private
- Gespielt wird über die Spotify-App am PC; ist sie mit dem Konto der sprechenden Person angemeldet, läuft alles über dieses Konto
- Wer kein eigenes Konto verbindet, nutzt wie bisher das Konto des Hauptprofils
- Beim Verbinden lässt Spotify jetzt die Wahl des Kontos zu; beim Löschen eines Profils wird dessen Spotify-Zugang mit gelöscht

## 1.10.0
- Neu: Kalender. „Was steht morgen an?“, „Trag Freitag um 15 Uhr Zahnarzt ein“, „Verschieb den Zahnarzt auf 16 Uhr“, „Lösch den Termin Friseur“
- Quellen: Google Kalender (Anmeldung mit eigenem Google-Projekt, lesen und eintragen), Apple/iCloud (App-spezifisches Passwort, lesen und eintragen), Home Assistant (lesen und eintragen) und geheime iCal-Adressen (nur lesen)
- Jedes Stimmprofil hat eigene Kalender: Jarvis nimmt immer die Kalender der Person, die gerade spricht; im Gast-Profil gibt es keinen Kalenderzugriff
- Ändern und Löschen nur nach Bestätigung; Termine aus dem Kalender auch im Morgen-Briefing und im Tagesabschluss
- Zugänge liegen nur lokal, das Apple-Passwort zusätzlich mit Windows verschlüsselt; nichts davon geht an die KI
## 1.9.5
- Verständlichere Meldung, wenn das ChatGPT-Kontingent aufgebraucht ist (mit Hinweis, wo man den Zeitpunkt zum Zurücksetzen sieht)

## 1.9.4
- Behoben: „Mit ChatGPT verbinden“ meldete „Invalid authorize request (ext_agent_host_id)“. Die Geräte-Kennung hat jetzt das von OpenAI verlangte Format urn:uuid:… und wird bei bestehenden Installationen automatisch ersetzt

## 1.9.3
- Setup zeigt bei Installation per Doppelklick immer die Zugangscode-Seite (ein gespeicherter Code ist verdeckt vorausgefüllt); automatische Updates laufen weiter ohne Nachfrage

## 1.9.2
- Einstellungen übersichtlich in Reitern: KI, Persönlichkeit, Sprache, Profile, Dienste, Desktop, System
- Jeder Reiter mit kurzer Erklärung und eigenem Bildlauf; Test-Knöpfe direkt beim passenden Bereich
- Unten nur noch „Speichern“ und „Abbrechen“

## 1.9.1
- Lively wird jetzt direkt von Livelys offizieller GitHub-Seite installiert (kostenlose Open-Source-Version, nur für dein Benutzerkonto, ohne Adminrechte, mit Prüfsumme) – ohne Microsoft Store

## 1.9.0
- HUD-Wallpaper jetzt auch kostenlos mit Lively Wallpaper, ohne Wallpaper Engine
- Einstellungen: Wallpaper Engine, Lively oder aus; „Lively einrichten“ installiert Lively ohne Adminrechte aus dem Microsoft Store und setzt das HUD
- Auf Wunsch auf allen Monitoren, nach Jarvis-Updates wird das HUD in Lively automatisch aktualisiert
- Farbe, Größe und Position lassen sich auch in Lively einstellen

## 1.8.1
- Release-Test angepasst: prüft im privaten Projekt das Setup mit Zugangscode

## 1.8.0
- Verteilung nur auf Einladung: Updates können aus einem privaten GitHub-Projekt kommen, jede Person bekommt einen eigenen Zugangscode
- Setup fragt bei der Erstinstallation nach dem Code und prüft ihn, Updates laufen danach ohne Nachfrage
- Einstellungen: Zugangscode für Updates eintragen, prüfen, entfernen
- Gesperrte oder fehlende Codes werden verständlich gemeldet, Jarvis läuft weiter
- Zugangsdaten-Dateien (Zugangscode, Spotify, ChatGPT) kann die KI nicht lesen

## 1.7.0
- Selbst-Ausbau neu: Jarvis lernt neue Fähigkeiten als lokale Skills im Installationsordner unter Skills
- Grundfunktionen kommen nur noch von GitHub, selbst gebaute Skills werden nie hochgeladen
- Skills baut die eingestellte KI (Claude, ChatGPT oder Gemini), ohne Git und Claude Code
- Jeder Skill wird im eigenen Prozess getestet, Fehler werden bis zu zweimal repariert, aktiv erst nach deiner Prüfung
- Skills-Menü: Schalter zum vorübergehenden Ausschalten, Löschen (Papierkorb), Ordner öffnen; auch per Sprache
- Vorhandene Skills lassen sich ändern, die vorige Version wird gesichert
- Skills bleiben bei Updates erhalten; defekte Skills werden angezeigt, legen Jarvis aber nicht lahm

## 1.6.1
- Behoben: Maus- und Tastatursteuerung funktionierte unter Windows nicht (Typfehler bei der Eingabe)

## 1.6.0
- Jarvis bedient den PC wie du – ohne Adminrechte
- Fenster anordnen: verschieben, Größe ändern, links/rechts andocken, Viertel, Mitte, auf einen anderen Monitor
- Programme bedienen über die Windows-Bedienungshilfe: Knöpfe, Felder, Menüs und Links erkennen, klicken, ausfüllen, auslesen
- Maus (klicken, ziehen, scrollen) und Tastatur (Text mit Umlauten, Tastenkürzel)
- PowerShell-Befehle als normaler Nutzer (jeder Befehl wird vorher bestätigt) und Dateien kopieren, verschieben, umbenennen, löschen (Papierkorb)
- Mehr Arbeitsschritte pro Auftrag, ältere Bildschirmfotos werden aus dem Verlauf entfernt
- Notbremse: Maus in die obere linke Bildschirmecke, Esc oder „Stopp“
- Vor Senden, Kaufen, Veröffentlichen oder Löschen fragt Jarvis nach; Passwörter tippt er nie
- Behoben: Absturz der Fehlermeldung, wenn die Update-Prüfung scheiterte

## 1.5.0
- Echtes Gespräch: Stellt Jarvis eine Rückfrage, hört er danach direkt zu – ohne „Hey Jarvis“
- Gesprächsmodus (Einstellungen oder „Gesprächsmodus an“): nach jeder Antwort kurz weiter zuhören
- Wartezeit einstellbar (Standard 7 Sekunden), optional leiser Ton; sagst du nichts, wartet er wieder auf „Hey Jarvis“
- Nur nach gesprochenen Eingaben, nicht nach getippten; Nachhall der eigenen Stimme wird herausgefiltert
- Jarvis stellt Rückfragen nur noch, wenn sie wirklich helfen

## 1.4.1
- Flüssigere, menschlichere Aussprache: Jarvis formuliert zusammenhängende Sätze mit Kommas nur, wo die Grammatik sie verlangt
- Keine künstlichen Pausen mehr durch Klammern, Kommas vor „und“/„oder“ und Gedankenstriche
- Sprechtempo minimal schneller (Gesprächs- statt Vorlesetempo, in den Einstellungen änderbar)

## 1.4.0
- Neuer KI-Anbieter: ChatGPT über das eigene Plus/Pro-Abo – offiziell über OpenAIs „Sign in with ChatGPT“, ohne API-Schlüssel
- Einstellungen: „Mit ChatGPT verbinden“, „Testen“, „Trennen“ (widerruft den Zugang bei OpenAI); schnelles Modell wird automatisch gewählt
- Alle Funktionen (Werkzeuge, Bildschirm ansehen, Smart Home, Spotify, Timer …) laufen auch mit ChatGPT
- Hintergrund-Nutzung des ChatGPT-Abos (Kennenlernen) nur mit ausdrücklicher Zustimmung
- Verständliche Meldungen bei aufgebrauchtem ChatGPT-Kontingent oder fehlendem Plus/Pro

## 1.3.1
- Spotify: Suche ohne den veralteten Parameter market=from_token (Ursache für „fehlende Berechtigung“); lehnt Spotify Zusatzangaben ab, sucht Jarvis automatisch einfacher
- Spotify: klare Meldung mit Anleitung, falls wirklich eine Berechtigung fehlt oder das Konto in der Entwickler-App nicht eingetragen ist
- Spotify-Test prüft jetzt auch die Suche (nicht nur die Geräte); Spotifys genaue Fehlermeldung landet im Fehlerprotokoll

## 1.3.0
- Stimmprofile: Jarvis erkennt an der Stimme, wer spricht, und nutzt dessen Gedächtnis, Anrede, Charakter, To-do-Liste und Wetter-Ort; Gast-Profil für unbekannte Stimmen; „Ich bin's, Name“; Profil-Auswahl im Hauptfenster
- Timer, Wecker (auch täglich/werktags, Schlummern) und Erinnerungen – überstehen Neustarts, klingeln bis „Stopp“
- Wetter (Open-Meteo), Nachrichten (Tagesschau, heise), Morgen-Briefing und Tagesabschluss
- Einkaufsliste (gemeinsam), To-do-Liste und Notizen (pro Person)
- PC-Steuerung: Lautstärke, Helligkeit, Sperren, Energiesparen, Herunterfahren/Neustarten mit Rückfrage; Systemstatus; Zwischenablage
- Dolmetscher-Modus mit Sprachausgabe in der Zielsprache
- Jarvis merkt sich pro Person, worum es im letzten Gespräch ging
- Begrüßung beim Heimkommen über Home Assistant
- Sprach-PIN für Haustürschloss, Alarmanlage und Garagentor (bleibt lokal)
- Hauptfenster etwas breiter, damit der Schalter „Lauschen“ wieder lesbar ist

## 1.2.1
- Mikrofon einstellbar (Einstellungen → Mikrofon): Empfindlichkeit für „Hey Jarvis“, Empfindlichkeit der Spracherkennung und Verstärkung für leise Mikrofone
- Neuer Mikrofontest mit Live-Pegel, Sprach-Schwelle und Anzeige, wie sicher „Hey Jarvis“ erkannt wird – Regler wirken sofort

## 1.2.0
- Spotify-Steuerung wie bei Alexa: „Spiel …“ (Song, Künstler, Album, Playlist, eigene Playlist, Lieblingssongs), Pause, Weiter, Nächstes/Vorheriges Lied, Lauter/Leiser, Lautstärke, Zufall, „Was läuft gerade?“
- Startet die Spotify-App bei Bedarf selbst und prüft nach jedem „Spiel …“, ob die Musik wirklich läuft (sonst zweiter Versuch)
- Ein Song läuft im Album weiter, statt nach einem Lied zu verstummen
- Steuerbefehle funktionieren ohne KI und ohne Ansage (schnell wie Alexa)
- Musik wird leiser, solange Jarvis zuhört oder spricht
- Spotify-Fenster mit Schritt-für-Schritt-Anleitung, „Mit Spotify verbinden“ und „Testen“; Anmeldung per PKCE, das Client-Secret wird nicht mehr gebraucht

## 1.1.1
- Update-Prüfung funktioniert auch, wenn GitHub das Anfrage-Limit erreicht (Ausweichweg ohne API)
- Nach dem Selbst-Ausbau fragt Jarvis seltener bei GitHub nach

## 1.1.0
- Einstellbarer Charakter: Butler, Einsatzroboter im TARS-Stil (Deadpan-Humor), Kumpel, Frech, Sachlich
- Neue Regler Ehrlichkeit und Gesprächigkeit, eigene Charakter-Beschreibung; per Sprache verstellbar („Ehrlichkeit auf 90 Prozent“)
- Jarvis lernt dich kennen: lernt im Hintergrund aus Gesprächen, stellt ab und zu Rückfragen, „Lern mich kennen“ startet eine Fragerunde
- Neues Fenster „Gedächtnis“: alles ansehen, ergänzen, einzeln löschen oder alles vergessen
- Gedächtnis jetzt nach Themen geordnet; doppelte Einträge werden erkannt

## 1.0.5
- Du kannst deine Spotify Client-ID und dein Client-Secret jetzt lokal in Jarvis eintragen.
- Jarvis legt beim Start die Datei spotify_config.json mit leeren Feldern an und beschränkt den Zugriff auf deinen Windows-Benutzer.
- In den Einstellungen gibt es den Knopf "Spotify-Zugang eintragen", der ein Fenster mit verdeckten Eingabefeldern öffnet.
- Eine Prüffunktion meldet verständlich, ob Client-ID oder Client-Secret fehlen. Die Meldung siehst du im Eingabefenster.
- Jarvis verweigert das Lesen dieser Datei, auch wenn du sie als Anhang auswählst, damit die Werte nicht an die KI oder in den Chat gelangen.
- Der Selbsttest hat eine Prüfung dafür bekommen, die mit einer temporären Datei arbeitet. Neue Werkzeuge für die KI gibt es noch nicht.

## 1.0.4
- Text auf dem Wallpaper erscheint Wort für Wort genau dann, wenn Jarvis es ausspricht (statt vorher und zu schnell)
- Beim Unterbrechen bleibt auf dem Wallpaper nur stehen, was wirklich gesagt wurde
- Natürlichere Aussprache: neue Standardstimme Florian, Tonhöhe nicht mehr künstlich verstellt
- Neue Stimmen: Seraphina, Andrew und Brian (mehrsprachig)
- Abkürzungen, Einheiten, Uhrzeiten, Listen und Klammern werden flüssig ausgesprochen (z. B. „14 Uhr 30“, „21,5 Grad“)
- Jarvis formuliert Antworten bewusst wie gesprochene Sprache
- Hinweis in der Statuszeile, wenn die Windows-Ersatzstimme einspringt

## 1.0.3
- Selbst-Ausbau: „Hey Jarvis, bau dir … ein“ – Jarvis programmiert sich mit Claude Code (dein Claude-Abo) selbst weiter
- Vor dem Veröffentlichen: Prüffenster mit allen Code-Änderungen und Ergebnis des Selbsttests, dann Veröffentlichen oder Verwerfen
- Selbsttest auf dem PC, bei Fehlern automatisch eine Reparatur-Runde
- Nach dem Hochladen meldet sich Jarvis, sobald GitHub die neue Version gebaut hat, und bietet das Update an
- Neue Einstellungen: Arbeitsordner und Claude-Modell für den Ausbau

## 1.0.2
- Per Sprache oder Text updaten: „Update dich“, „Such nach Updates“, „Welche Version hast du?“
- Per Sprache oder Text neu starten: „Starte neu“
- Kurze Befehle funktionieren auch ohne KI-Anbieter; frei formulierte Wünsche erkennt die KI
- „Hey Jarvis, stopp“ während der Ansage bricht ein angekündigtes Update/einen Neustart ab

## 1.0.1
- Unterbrechen wie bei Alexa: „Hey Jarvis“ sagen, während er spricht – er verstummt sofort und hört zu
- „Hey Jarvis, stopp“ (oder „danke“, „sei still“, „vergiss es“) bricht ab, ohne eine neue Frage zu stellen
- Neuer Stopp-Knopf, Esc-Taste und Stopp im Symbol unten rechts
- Unterbrechen in den Einstellungen abschaltbar

## 1.0.0
- Erste Version mit Installer und automatischen Updates über GitHub-Releases
- Chat per Text und Sprache, Aktivierungswort „Hey Jarvis“ (oder „Jarvis“ mit Picovoice-Schlüssel)
- Natürliche Neural-Stimmen, Humor-Regler (auch per Sprachbefehl)
- KI-Anbieter: Google Gemini, OpenRouter, Ollama oder Claude über das eigene Claude-Abo (Claude Code)
- Programme starten (auch Store-Apps und Steam-Spiele), Fenster steuern, Webseiten/Dateien öffnen
- Home-Assistant-Steuerung, Bildschirm-Analyse, Dateien und Webseiten lesen, Gedächtnis
- HUD-Live-Wallpaper für Wallpaper Engine, Hintergrundmodus mit Symbol im Infobereich
