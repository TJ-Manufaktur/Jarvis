# Jarvis-Boxen – Schnittstelle für die Firmware

Eine Jarvis-Box (z. B. XIAO ESP32S3 + INMP441 + MAX98357A + LED-Ring) ist nur Mikrofon, Lautsprecher und Licht.
Das Hirn ist Jarvis auf dem PC (später auf einem festen Knotenpunkt). Home Assistant hat mit der Box nichts zu tun.

## Verbindung

- WebSocket `ws://<Jarvis-PC>:8766/box` im Heimnetz (Port in Jarvis unter Einstellungen > Boxen).
- In Jarvis muss „Jarvis-Boxen zulassen“ an sein. Windows fragt beim ersten Mal nach der Firewall: „Private Netzwerke“ erlauben.
- Erste Nachricht der Box (Text, JSON):
  - Koppeln (einmalig): `{"typ": "koppeln", "id": "kueche-1", "name": "Kuechenbox", "raum": "Kueche", "code": "123456"}`
    Den Code zeigt Jarvis bei „Neue Box koppeln“ (10 Minuten gültig, höchstens 5 Versuche).
    Antwort: `{"typ": "gekoppelt", "id": "...", "token": "..."}` – das Token dauerhaft in der Box speichern (NVS).
  - Danach bei jedem Start: `{"typ": "hallo", "id": "kueche-1", "token": "..."}`
  - Bei Fehler: `{"typ": "fehler", "grund": "..."}`, dann schließt Jarvis die Verbindung (Box: neu koppeln anbieten).
- Jarvis antwortet `{"typ": "willkommen", "eingang": {"rate": 16000, "kanaele": 1, "bits": 16}, "ausgabe": {"rate": 22050, "kanaele": 1, "bits": 16}}`.
- Alle 20 s sendet Jarvis WebSocket-Pings (aiohttp heartbeat). Zusätzlich darf die Box `{"typ": "ping"}` schicken → `{"typ": "pong"}`.
- Verbindung weg: Box versucht alle 5 s neu zu verbinden, LED-Ring zeigt „offline“.

## Sprechen (Box → Jarvis)

1. Box erkennt das Aktivierungswort selbst (z. B. microWakeWord auf dem ESP32-S3) oder der Knopf wird gedrückt.
2. `{"typ": "aufnahme_start"}`
3. Binärnachrichten mit PCM, 16 kHz, mono, 16 bit little endian (z. B. alle 100 ms 3200 Bytes).
4. Nach ca. 1 s Stille (VAD in der Box) oder beim Loslassen: `{"typ": "aufnahme_ende"}`. Höchstens 20 s.
5. Jarvis erkennt den Text, antwortet und schickt die Antwort als Ton (siehe unten).
6. Folgefragen: Danach kommt `{"typ": "zuhoeren", "sekunden": 5}`. Die Box nimmt dann ohne Aktivierungswort auf,
   sobald jemand innerhalb dieser Zeit spricht (wieder mit `aufnahme_start` ... `aufnahme_ende`), sonst nichts.

## Ton (Jarvis → Box)

- `{"typ": "ton_start", "rate": 22050, "kanaele": 1, "art": "sprache|musik|durchsage|gegensprechen"}`
  Die Rate steht immer dabei: 22050 für Sprache und Musik, 16000 beim Gegensprechen.
- Danach Binärnachrichten mit PCM (16 bit mono). Jarvis schickt ungefähr in Echtzeit, die Box sollte ca. 0,5–1 s puffern.
- `{"typ": "ton_ende"}` – Puffer ausspielen, dann still.
- `{"typ": "stopp"}` – sofort still, Puffer verwerfen.
- `{"typ": "lautstaerke", "wert": 0..100}` (optional).

## Licht

`{"typ": "led", "zustand": "..."}` mit `bereit`, `hoert`, `denkt`, `spricht`, `musik`, `durchsage`, `gegensprechen`,
`fehler`, `stumm`. Vorschlag: hoert = Ring cyan pulsierend, denkt = cyan kreisend, spricht = cyan im Takt,
gegensprechen = grün (muss deutlich sichtbar sein – jemand hört mit), fehler = rot kurz.

## Knopf

`{"typ": "knopf", "aktion": "stopp"}` beendet Sprechen, Musik, Wecker und Gegensprechen an dieser Box.

## Gegensprechen

- Jarvis schickt `{"typ": "mikro", "an": true}`: Die Box schickt dann laufend Mikrofon-PCM (16 kHz, wie oben, ohne
  `aufnahme_start`), bis `{"typ": "mikro", "an": false}` kommt. Vorher kommt immer ein Gong.
- LED-Ring zeigt `gegensprechen`, solange das Mikrofon offen ist. Ende nach Knopf, „auflegen“, 25 s Stille oder 3 Minuten.
- In Jarvis lässt sich Gegensprechen pro Box ausschalten.

## Was eine Box darf

Von einer Box aus kann man fragen, Timer/Wecker/Erinnerungen stellen (sie klingeln dann auch an dieser Box), Radio,
Podcasts und Einschlafgeräusche hören, Durchsagen machen, Gegensprechen, Smart Home schalten (Raum der Box ist der
Standard), Listen, Kalender lesen, Kochmodus, Pakete. **Den PC steuern kann eine Box nie** (keine Programme, Dateien,
Maus/Tastatur, Updates, Spotify am PC). Rückfragen, die eine Bestätigung am PC bräuchten, werden abgelehnt.
