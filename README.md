# Jarvis

Persönlicher KI-Butler für Windows: Chat per Text oder Sprache, Aktivierungswort „Hey Jarvis“, natürliche Stimme,
einstellbarer Humor, HUD-Live-Wallpaper, Bildschirm ansehen, Dateien und Webseiten lesen, Programme starten,
Fenster steuern und Home Assistant bedienen.

## Installation

**Empfohlen – Installer**
1. Unter [Releases](https://github.com/TJ-Manufaktur/Jarvis/releases/latest) die Datei `Jarvis-Setup.exe`
   herunterladen und starten.
2. Der Installer lädt die neueste Version direkt von GitHub, prüft die Prüfsumme und installiert nach
   `%LOCALAPPDATA%\Programs\Jarvis` (keine Admin-Rechte nötig). Eine **Verknüpfung auf dem Desktop** wird angelegt,
   auf Wunsch auch ein **Autostart** beim Anmelden.
3. Windows-SmartScreen warnt evtl. („Unbekannter Herausgeber“), weil der Installer nicht signiert ist:
   „Weitere Informationen“ → „Trotzdem ausführen“.

**Updates** kommen automatisch: Beim Start prüft Jarvis GitHub auf eine neue Version (abschaltbar in den
Einstellungen, dort auch „Nach Updates suchen“). Nach Bestätigung wird der Installer im Hintergrund geladen,
Jarvis beendet, aktualisiert und neu gestartet. Einstellungen und Gedächtnis bleiben erhalten.

**Zugangscode (privater Weg):** Jarvis wird über das private Projekt `TJ-Manufaktur/Jarvis-Updates` verteilt.
Das Setup fragt bei der Erstinstallation nach einem persönlichen Zugangscode und speichert ihn in
`%LOCALAPPDATA%\Jarvis\zugangscode.txt`. Updates laufen danach ohne Nachfrage. Code ändern: Einstellungen →
„Zugangscode für Updates“. Ein gesperrter Code bekommt keine Updates mehr, Jarvis läuft aber weiter.
Einrichtung für den Betreiber: siehe `VERTEILUNG.md`.

**Per Befehl:** „Hey Jarvis, update dich“ installiert eine neue Version sofort (ohne Rückfrage) und startet neu.
„Such nach Updates“ bzw. „Welche Version hast du?“ schaut nur nach. „Starte neu“ startet Jarvis neu.

## Gespräch statt Kommandos

Stellt Jarvis eine Rückfrage („In welchem Raum?“), hört er danach direkt zu – du antwortest einfach, ohne „Hey Jarvis“.
Im **Gesprächsmodus** („Gesprächsmodus an“ oder Einstellungen → Gespräch) hört er nach jeder Antwort ein paar Sekunden
weiter zu. Sagst du nichts, wartet er wieder auf „Hey Jarvis“. Wartezeit und ein optionaler leiser Ton sind einstellbar.

## PC bedienen
Jarvis kann deinen PC bedienen wie du selbst – ohne Adminrechte. Zum Beispiel:
- „Schieb Chrome auf den zweiten Monitor“, „Spotify links, Outlook rechts“, „Mach das Fenster 1200 mal 800“
- „Öffne den Editor und schreib eine Einkaufsliste“, „Klick im Explorer auf Downloads“
- „Verschieb alle PDFs aus Downloads in Dokumente/Rechnungen“, „Wie viel Speicher ist frei?“

Er schaut sich das Fenster an (Bedienungshilfe oder Bildschirmfoto), handelt und prüft das Ergebnis.
PowerShell-Befehle und Löschen bestätigst du vorher, gelöscht wird in den Papierkorb. Vor Senden, Kaufen
oder Veröffentlichen fragt er nach, Passwörter tippt er nie.
**Notbremse:** Maus in die obere linke Bildschirmecke schieben, Esc drücken oder „Stopp“ sagen.

## Mehrere Personen (Stimmprofile)

Jarvis erkennt an der Stimme, wer spricht, und nutzt dann dessen **Gedächtnis, Anrede, Charakter, To-do-Liste und
Wetter-Ort**. Einrichten: Einstellungen → **Stimmprofile** → Person anlegen (mit Einverständnis) → **Stimme anlernen**
(5 Sätze vorlesen). Danach schaltet Jarvis nach „Hey Jarvis“ automatisch um. Bei kurzen Befehlen („Pause“) oder
unsicherer Erkennung bleibt das aktuelle Profil; unbekannte Stimmen gelten als **Gast** (kein Zugriff auf persönliche
Daten). Umschalten geht auch mit „Ich bin's, Lisa“ oder über die Auswahl im Hauptfenster.
Gespeichert wird nur ein Stimmabdruck (Zahlen, keine Aufnahme), nur lokal. **Kein Sicherheitsschloss** – dafür gibt
es die Sprach-PIN.

## Alltag

- **Timer, Wecker, Erinnerungen**: „Timer 10 Minuten“, „Weck mich um 6:30 werktags“, „Erinnere mich in 20 Minuten an
  die Wäsche“, „Erinnere mich morgen um 15 Uhr an den Zahnarzt“. Klingelt, bis du „Stopp“ / „Hey Jarvis“ sagst,
  „Schlummern“ verschiebt den Wecker um 9 Minuten. Verpasste Erinnerungen meldet Jarvis beim nächsten Start.
- **Wetter** (Wetter-Ort in den Einstellungen), **Nachrichten** (Tagesschau, heise), **Morgen-Briefing**
  („Guten Morgen“ / „Was steht heute an?“) und **Tagesabschluss** („Was steht morgen an?“).
- **Listen**: Einkaufsliste (gemeinsam), To-do-Liste und Notizen (pro Person).
- **PC**: Lautstärke, Helligkeit (nur Laptop-Bildschirme), Sperren, Energiesparmodus, Herunterfahren/Neustarten
  (mit Rückfrage, „Abbrechen“ möglich), Systemstatus (CPU, RAM, Speicher, Akku; Temperaturen mit LibreHardwareMonitor),
  Zwischenablage („Übersetz, was ich kopiert habe“).
- **Dolmetscher**: „Starte den Dolmetscher für Türkisch“ – Jarvis übersetzt jeden Satz in beide Richtungen und spricht
  ihn aus, bis „Dolmetscher beenden“.
- **Letztes Gespräch**: Jarvis merkt sich pro Person kurz, worum es zuletzt ging („Wo waren wir stehen geblieben?“).
- **Willkommen zu Hause**: Mit einer Home-Assistant-Person je Profil (Einstellungen) begrüßt dich Jarvis beim Heimkommen.
- **Sprach-PIN** (Einstellungen): Vor Aufschließen, Alarm-Entschärfen und Garagentor-Öffnen fragt Jarvis nach der PIN –
  sprechen oder tippen; sie wird nur lokal geprüft und nie an die KI geschickt. Drei Fehlversuche sperren 5 Minuten.

## Mikrofon einstellen

Einstellungen → **Mikrofon**: *Empfindlichkeit „Hey Jarvis“* (reagiert er nicht → erhöhen, springt er ohne Grund an →
verringern), *Empfindlichkeit Spracherkennung* (bricht er beim Sprechen ab oder hört dich nicht → erhöhen; laute
Umgebung → verringern) und *Verstärkung* für leise Mikrofone. **Mikrofon testen** zeigt live Pegel, Schwelle und wie
sicher „Hey Jarvis“ erkannt wird; die Regler wirken dabei sofort.

## Spotify (wie bei Alexa)

„Hey Jarvis, spiel Highway to Hell von AC/DC“, „Spiel meine Playlist Autofahrt“, „Spiel meine Lieblingssongs“,
„Spiele Musik von Rammstein“, „Pause“, „Weiter“, „Nächstes Lied“, „Lauter“, „Lautstärke auf 30 Prozent“,
„Was läuft gerade?“. Ist die Spotify-App zu, startet Jarvis sie selbst und prüft nach jedem „Spiel …“, ob die Musik
wirklich läuft. Während Jarvis zuhört oder spricht, wird die Musik leiser gedreht.

**Einmalig einrichten** (Einstellungen → „Spotify einrichten und verbinden“): Spotify-Developer-Dashboard öffnen,
App anlegen, als Redirect-URI `http://127.0.0.1:8766/callback` eintragen, „Web API“ anhaken, Client-ID in Jarvis
eintragen, „Mit Spotify verbinden“. **Spotify Premium ist nötig** – Spotify erlaubt die Steuerung der Wiedergabe über
die Schnittstelle nur mit Premium.

**Eigenes Konto pro Person:** Im Spotify-Dashboard bei der App unter „User Management“ die Spotify-E-Mail der Person
eintragen (höchstens 5), dann in Jarvis bei „Spotify-Konto für“ die Person wählen und mit ihrem Konto verbinden.
Ihre Playlists und Lieblingssongs spielt Jarvis dann, wenn sie spricht.

## Kalender

„Was steht morgen an?“, „Habe ich Freitag Zeit?“, „Trag Freitag um 15 Uhr Zahnarzt ein“, „Verschieb den Zahnarzt
auf 16 Uhr“, „Lösch den Termin Friseur“. Ändern und Löschen fragt Jarvis vorher nach. Die Termine kommen auch ins
Morgen-Briefing.

Einstellungen → Dienste → „Kalender einrichten“, oben die Person wählen (jedes Stimmprofil hat eigene Kalender):
- **Home Assistant:** „HA-Kalender laden“, die Kalender dieser Person anhaken, „Auswahl speichern“.
- **Google (lesen und eintragen):** einmalig ein Google-Cloud-Projekt mit „Google Calendar API“, App auf „In Produktion“,
  Client vom Typ „Desktop-App“ anlegen und dessen JSON mit „Zugangsdatei laden“ einlesen, dann „Mit Google anmelden“.
  Ohne Prüfung durch Google erscheint die Warnung „App nicht überprüft“ und es gehen höchstens 100 Personen.
- **Nur lesen:** die „Geheime Adresse im iCal-Format“ aus den Google-Kalender-Einstellungen einfügen.
- **Apple/iCloud:** Apple-ID und ein App-spezifisches Passwort von appleid.apple.com.

## Eigenes Aktivierungswort

Einstellungen → Sprache → „Eigenes Aktivierungswort“: ein Wort eintippen (z. B. „Hey Max“), dann „Wort testen und
Empfindlichkeit einstellen“ – das Wort dreimal sagen und kurz normal reden, Jarvis stellt die Empfindlichkeit selbst ein.
Ohne Training und komplett lokal (sherpa-onnx, englisches Modell: englisch klingende, zweisilbige Wörter klappen am besten).

## Stream (OBS und Twitch)

Einstellungen → Stream.
- **OBS-Overlay:** in OBS eine Browserquelle mit `http://127.0.0.1:8765/obs` (1920×1080) anlegen – das HUD ohne
  Hintergrund. Jarvis' Stimme kommt über „Anwendungsaudioaufnahme“ → Fenster „Jarvis“ in den Stream.
- **Twitch-Chat:** auf dev.twitch.tv/console eine Anwendung registrieren (Kategorie „Chat Bot“, Client-Typ „Öffentlich“,
  Redirect-URL `http://localhost`), Client-ID eintragen, „Mit Twitch verbinden“ und den Code bestätigen. Zuschauer fragen
  mit `!jarvis …`; wer darf, wie Jarvis antwortet (Sprechen, Chat, beides) und die Abklingzeiten sind einstellbar.
  Für Zuschauer steuert Jarvis nichts und folgt keinen Anweisungen aus dem Chat.

## Persönlichkeit und Gedächtnis

**Charakter** wählst du im Hauptfenster: Butler (klassischer Jarvis), Einsatzroboter im TARS-Stil (Deadpan-Humor),
Kumpel, Frech oder Sachlich. Dazu kommen die Regler **Humor**, **Ehrlichkeit** und **Gesprächigkeit** und eine
**eigene Beschreibung** (Einstellungen). Per Sprache geht das auch: „Ehrlichkeit auf 90 Prozent“, „Sei wie TARS“,
„Sei gesprächiger“.

**Kennenlernen:** Jarvis lernt im Hintergrund aus euren Gesprächen dazu (nur was du selbst sagst, nichts zu Gesundheit,
Geld, Religion oder Politik) und fragt ab und zu nach. „Lern mich kennen“ startet eine Fragerunde. Im Fenster
**Gedächtnis** siehst du alles, kannst Einträge ergänzen, einzeln löschen oder alles vergessen lassen. Das Gedächtnis
liegt lokal auf deinem PC; für Antworten wird es an den gewählten KI-Anbieter mitgeschickt. Automatisches Lernen und
Rückfragen lassen sich in den Einstellungen abschalten.

## Selbst-Ausbau: Skills

Jarvis kann sich auf Auftrag neue Fähigkeiten beibringen, z. B. „Hey Jarvis, lerne mir morgens zu sagen, ob ich einen
Regenschirm brauche“. Die Grundfunktionen kommen immer von GitHub (Updates). Was Jarvis sich selbst baut, ist ein
**Skill**. Er liegt nur auf deinem PC im Installationsordner unter `Skills\` und wird nie hochgeladen. So kann niemand
über Jarvis das GitHub-Projekt verändern.

1. Jarvis fragt einmal nach, ob er den Skill bauen soll.
2. Im Hintergrund programmiert die eingestellte KI (Claude, ChatGPT oder Gemini) den Skill. Jarvis testet ihn in einem
   eigenen Prozess und lässt Fehler bis zu zweimal reparieren. Du kannst Jarvis solange normal nutzen.
3. Ein Fenster zeigt Code und Testergebnis. **Skill aktivieren** speichert ihn, **Verwerfen** löscht den Entwurf.
4. Ändern: „Ändere den Skill Spritpreis, er soll auch Diesel nennen“. Die vorige Version bleibt als `skill_vorher.py` liegen.

**Skills-Menü** (Einstellungen → Skills, Tray-Menü oder „Zeig meine Skills“): Mit dem Schalter schaltest du einen Skill
vorübergehend aus und wieder ein, ganz ohne Neustart. „Löschen“ verschiebt ihn in den Papierkorb. Das geht auch per
Sprache: „Schalte den Skill Spritpreis aus“.

Skills bleiben bei Updates erhalten. Protokoll: `%LOCALAPPDATA%\Jarvis\ausbau_protokoll.log`.

**Neue Version veröffentlichen (für Entwickler)**
1. Änderungen machen, `APP_VERSION` in `assistent.py` erhöhen (z. B. `1.0.1`), Eintrag in `CHANGELOG.md`.
2. Auf `main` pushen. GitHub Actions baut die .exe und den Installer, führt den Selbsttest aus und
   veröffentlicht das Release `v1.0.1`. Alle installierten Jarvis-Versionen bieten das Update beim nächsten Start an.

**Alternativ aus dem Quellcode:** Python 3.11 oder 3.12 installieren („Add python.exe to PATH“ anhaken),
`start.bat` doppelklicken (`start_mit_fehleranzeige.bat` zeigt Fehler an, `exe_bauen.bat` baut eine lokale .exe).

## Erste Schritte
1. Jarvis über die Desktop-Verknüpfung starten → **Einstellungen**.
2. **KI-Anbieter** wählen (siehe unten) und ggf. Schlüssel eintragen, mit **„Stimme testen“** die Stimme prüfen, **Speichern**.
3. „Hey Jarvis“ sagen – oder auf **Sprechen** klicken.

**Unterbrechen wie bei Alexa:** Während Jarvis spricht, einfach erneut „Hey Jarvis“ sagen – er verstummt sofort
und hört deine neue Frage. „Hey Jarvis, stopp“ (oder „danke“, „sei still“) beendet ihn nur. Alternativ: Knopf
**Stopp**, Taste **Esc** oder „Stopp“ im Symbol unten rechts. Tipp: Mit Kopfhörern oder etwas leiserer Box klappt
das Unterbrechen am zuverlässigsten.

Selbsttest: `Jarvis.exe --selftest` (Ergebnis in `%TEMP%\jarvis_selftest.txt`).
Fehlerprotokoll: `%LOCALAPPDATA%\Jarvis\jarvis_fehler.log`.

## KI-Anbieter

| Anbieter | Kosten | Einrichtung | Hinweis |
|---|---|---|---|
| **Google Gemini** (Standard) | kostenlos mit Tageslimit | Auf aistudio.google.com mit Google-Konto anmelden → „Get API key“ → Schlüssel in die Einstellungen | Im kostenlosen Tarif darf Google deine Eingaben zur Verbesserung nutzen. Nichts Vertrauliches zeigen. |
| **OpenRouter** | Modelle mit „:free“ kostenlos, sonst Guthaben | openrouter.ai → Keys | Gratis nur 50 Anfragen pro Tag; eine Frage an Jarvis kann mehrere Anfragen brauchen. |
| **Ollama** | komplett kostenlos, läuft auf deinem PC | ollama.com installieren, dann z. B. `ollama pull qwen3.5:9b` | Braucht eine gute Grafikkarte; ohne ist es langsam. Bildschirm-Analyse nur mit Bild-Modellen. |

| **Claude über dein Abo** | keine Extrakosten, zählt zu deinen Abo-Limits | Claude Code installieren und anmelden (siehe unten) | Pro-, Max-, Ultra- oder Team-Abo nötig. Pro Antwort 2–5 Sekunden langsamer, weil jedes Mal Claude Code startet. |

Beim Wechsel des Anbieters trägt das Programm automatisch ein passendes Modell ein.

### Claude über dein Claude-Abo einrichten

Jarvis nutzt dafür die offizielle Kommandozeile **Claude Code** („claude -p“). Die Nutzung läuft über deine normale Claude-Anmeldung und zählt zu den Limits deines Abos, also dieselben Limits wie im Chat.

1. **PowerShell** öffnen (Windows-Taste, „PowerShell“ tippen) und eingeben:
   `irm https://claude.ai/install.ps1 | iex`
2. Ein **neues** PowerShell-Fenster öffnen und `claude` eingeben. Es öffnet sich der Browser, dort mit deinem Claude-Konto anmelden. Danach das Fenster mit `/exit` schließen.
3. In Jarvis unter Einstellungen den Anbieter **„Claude über dein Claude-Abo“** wählen. Modell: `haiku` (schnell, Standard) oder `sonnet` (klüger, verbraucht dein Limit schneller).

Prüfen, ob es klappt: In PowerShell `claude --version` eingeben, das sollte eine Versionsnummer zeigen.

**Welcher Anbieter für wen?**
- **ChatGPT Plus oder Pro**: „ChatGPT über dein Plus/Pro-Abo“ wählen, in den Einstellungen **Mit ChatGPT verbinden**,
  im Browser anmelden und der Nutzung des Plans zustimmen – fertig, kein API-Schlüssel. Das ist OpenAIs offizieller Weg
  („Sign in with ChatGPT“) für Open-Source-Programme. Es zählt gegen dein ChatGPT-Kontingent (Plus: 5-Stunden- und
  Wochenlimit). Hintergrund-Nutzung (Kennenlernen) nur, wenn du das Häkchen setzt.
- **ChatGPT Free, Go oder gar kein Abo**: **Google Gemini** (kostenlos, Schlüssel in 2 Minuten bei aistudio.google.com).
- **Claude Pro/Max**: „Claude über dein Claude-Abo“ (Claude Code installiert und angemeldet) – gedacht für den
  eigenen, persönlichen Gebrauch.

## Bedienung

- **„Hey Jarvis“** bzw. **„Jarvis“** sagen → kurzer Piepton → Frage stellen. Während er antwortet, hört er nicht zu, damit er sich nicht selbst hört.
- Schalter **„Lauschen“** unten rechts schaltet das Aktivierungswort an und aus.
- **Humor-Regler**: 0 % = rein sachlich, 50 % = trockene Randbemerkungen, 100 % = frech-sarkastischer Butler. Per Sprache: „Jarvis, Humor auf 80 Prozent“ oder „sei mal ernster“.
- **Stimmen**: **Florian** (Deutsch, sehr natürlich) ist Standard. Ebenfalls sehr natürlich: **Seraphina** (weiblich) sowie die mehrsprachigen **Andrew** und **Brian** (sprechen Deutsch mit leichtem Akzent). Mit **Ryan** (britisch) antwortet er auf Englisch und klingt am meisten nach Butler. Tipp: Stimmhöhe auf +0Hz lassen – verstellte Tonhöhe klingt schnell künstlich.
- **Text auf dem Wallpaper** erscheint Wort für Wort genau im Takt der Stimme; wird er unterbrochen, bleibt nur das Gesagte stehen.

## Jarvis im Hintergrund mit HUD-Wallpaper

Jarvis kann unsichtbar im Hintergrund laufen. Als Oberfläche dient dann ein animiertes Live-Wallpaper: Es zeigt, ob er bereit ist, zuhört, nachdenkt oder spricht, dazu Uhrzeit, CPU/Speicher und das letzte Gespräch. Deine Desktop-Symbole und Fenster kannst du ganz normal benutzen.

**Wallpaper einrichten (Wallpaper Engine):**
1. Wallpaper Engine öffnen → unten links **„Wallpaper öffnen“** → **„Aus Datei öffnen“**.
2. `index.html` im Wallpaper-Ordner auswählen. Den Ordner öffnest du in Jarvis unter **Einstellungen → „Wallpaper-Ordner öffnen“** oder über das Startmenü (**„Jarvis HUD-Wallpaper-Ordner“**). Normalerweise: `%LOCALAPPDATA%\Programs\Jarvis\_internal\wallpaper\index.html`.
3. Rechts in den Wallpaper-Einstellungen kannst du **Farbe, Größe und Position** (Mitte/Links/Rechts) anpassen.

**Kostenlos mit Lively Wallpaper (ohne Wallpaper Engine):**
1. Einstellungen → Abschnitt **„Wallpaper (HUD)“** → **„Lively einrichten“**.
2. Jarvis installiert bei Bedarf die kostenlose Lively-Version von Livelys offizieller GitHub-Seite (für dein
   Benutzerkonto, ohne Adminrechte, mit Prüfsumme), legt das
   HUD in Livelys Bibliothek und setzt es als Wallpaper – auf Wunsch auf allen Monitoren.
3. Beim Start bringt Jarvis Lively mit und aktualisiert das HUD nach Updates automatisch. Farbe, Größe und Position
   stellst du in Lively beim Wallpaper „Jarvis HUD“ ein. Pausieren bei Spielen/Vollbild regelt Lively selbst.
Lively ist ein eigenes, quelloffenes Programm (GPL-3, rocksdanister/lively). Jarvis ruft es nur auf.
Stellst du in Jarvis „Wallpaper Engine“ oder „Aus“ ein, schließt Jarvis das HUD in Lively wieder.

Ohne Wallpaper Engine kannst du `wallpaper\index.html` auch einfach im Browser öffnen (F11 für Vollbild). Mit `index.html?demo` läuft eine Vorführung ohne Jarvis.

**Jarvis in den Hintergrund schicken:**
- Knopf **„Ausblenden“** oder Fenster schließen (X): Jarvis läuft weiter, unten rechts im Infobereich erscheint ein Symbol. Rechtsklick darauf → „Fenster anzeigen“ oder „Beenden“.
- In den Einstellungen **„Beim Start direkt im Hintergrund laufen“** anhaken: Dann startet Jarvis gleich unsichtbar.
- Rückfragen (z. B. „Datei speichern?“) holen das Fenster automatisch nach vorn.

Die Verbindung zum Wallpaper läuft über `127.0.0.1:8765`, also nur auf deinem PC, nicht im Netzwerk.

## Was du sagen kannst

- „Was siehst du auf meinem Bildschirm?“
- „Fasse die angehängte PDF zusammen“ (Knopf **Datei anhängen**)
- „Such nach dem Preis vom Home Assistant Green“
- „Merk dir, dass ich Kleinunternehmer bin“ / „Vergiss alles zu XY“
- „Starte Steam“ / „Öffne Bambu Studio“ / „Starte Counter-Strike“ (auch Store-Apps und Steam-Spiele)
- „Minimiere Chrome“ / „Maximiere Spotify“ / „Zeig mir den Desktop“ / „Hol Discord nach vorn“
- „Schließ den Editor“ (das Programm fragt selbst, ob du speichern willst)
- „Öffne youtube.de“ / „Öffne meinen Downloads-Ordner“
- „Mach das Licht im Büro aus“ / „Wie viel Strom erzeugt die PV gerade?“

## Wenn etwas nicht geht

- **Spracherkennung bricht beim Sprechen ab**: In den Einstellungen die **Sprechpause** erhöhen (z. B. 2.0 Sekunden). Das ist die Stille, nach der Jarvis annimmt, dass du fertig bist.
- **Programm wird nicht gefunden**: Sag den Namen so, wie er im Startmenü steht. Jarvis sucht dann ähnliche Namen und fragt nach, wenn es mehrere gibt.

- **Aktivierungswort startet nicht**: In der Statuszeile steht der Grund. Meist fehlt `pyaudio` oder `openwakeword`. Klicken auf **Sprechen** funktioniert trotzdem.
- **Stimme klingt nach Windows-Standard**: Die Neural-Stimmen brauchen Internet. Ohne Internet springt die (roboterhafte) Windows-Stimme ein – das zeigt Jarvis dann in der Statuszeile an.
- **„Limit erreicht“**: Das Tageslimit des Anbieters ist voll. Morgen geht es weiter, oder Anbieter wechseln.
- **Modell nicht gefunden**: Der Modellname hat sich geändert. Bei Gemini auf ai.google.dev, bei OpenRouter auf openrouter.ai/models den aktuellen Namen nachsehen.

## Datenschutz

- Das Aktivierungswort wird **lokal** erkannt, dafür geht kein Ton ins Internet.
- Deine gesprochene Frage geht danach an die Google-Spracherkennung, die Antwort an die Microsoft-Sprachausgabe.
- Nachrichten, Screenshots und Dateiinhalte gehen an OpenRouter bzw. das gewählte KI-Modell.
- Dateien schreibt er nur nach Bestätigung, löschen kann er nichts. Bei Schlössern, Alarm, Rollläden und Garagentor fragt er vorher.

## Gespeicherte Dateien

- Einstellungen: `%USERPROFILE%\.ki_assistent.json`
- Gedächtnis: `%USERPROFILE%\.ki_assistent_gedaechtnis.json`
