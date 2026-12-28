"""Test fuer werkzeugwahl.py (ohne Internet)."""
import json

import werkzeugwahl as w

FAELLE = {
    "Wie wird das Wetter morgen?": "wetter",
    "Mach das Licht im Büro aus": "ha_aktion",
    "Spiel Musik von Queen": "spotify_abspielen",
    "Mach leiser": "pc_steuern",
    "Öffne Steam": "programm_starten",
    "Stell einen Timer auf zehn Minuten": "erinnerung_stellen",
    "Lösch meinen Wecker": "erinnerungen_verwalten",
    "Was steht morgen an?": "kalender_termine",
    "Trag Freitag 15 Uhr Zahnarzt ein": "kalender_eintragen",
    "Setz Milch auf die Einkaufsliste": "liste",
    "Wo ist mein Paket?": "pakete",
    "Wo habe ich den Ersatzschlüssel hingelegt?": "ablageort",
    "Was siehst du auf meinem Bildschirm?": "bildschirm_ansehen",
    "Schieb das Fenster auf den linken Monitor": "fenster_steuern",
    "Lies mir die PDF im Ordner Downloads vor": "datei_lesen",
    "Humor auf 80 Prozent": "humor_einstellen",
    "Bring dir bei, Würfel zu werfen": "jarvis_erweitern",
    "Koch mit mir Lasagne": "kochmodus",
    "Was gibt's Neues?": "nachrichten",
    "Übersetz ab jetzt ins Englische": "dolmetscher",
}


def _namen(liste):
    return {t["function"]["name"] for t in liste}


def _aufruf(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "1", "function": {"name": name, "arguments": json.dumps(args)}}]}


def pruefen(alle):
    frage = lambda t: {"role": "user", "content": t}
    zugeordnet = w.GRUND.union(*(x for x, _ in w.BEREICHE.values()))
    assert zugeordnet == _namen(alle), zugeordnet ^ _namen(alle)      # jedes Werkzeug ist erreichbar, keins vertippt
    for text, erwartet in FAELLE.items():
        teil = w.auswahl(alle, [frage(text)])
        assert erwartet in _namen(teil), (text, erwartet, sorted(_namen(teil)))
        assert w.NACHLADEN in _namen(teil) and len(teil) < len(alle), text
    # Folgefrage behaelt den Bereich, nach drei weiteren Fragen faellt er weg
    assert "kalender_termine" in _namen(w.auswahl(alle, [frage("Welche Termine habe ich?"), frage("Und danach?")]))
    assert "kalender_termine" not in _namen(w.auswahl(alle, [frage("Welche Termine habe ich?")] + [frage("Aha")] * 3))
    # Nachladen, benutzte Werkzeuge, kaputte Argumente, unbekannte Werkzeuge (Skills)
    assert "maus" in _namen(w.auswahl(alle, [frage("Hm"), _aufruf(w.NACHLADEN, bereich="bedienen")]))
    assert "pakete" in _namen(w.auswahl(alle, [frage("Hm"), _aufruf("pakete")]))
    kaputt = _aufruf(w.NACHLADEN)
    kaputt["tool_calls"][0]["function"]["arguments"] = "{"
    w.auswahl(alle, [frage("Hm"), kaputt])
    skill = {"type": "function", "function": {"name": "mein_skill", "description": "", "parameters": {}}}
    assert "mein_skill" in _namen(w.auswahl(alle + [skill], [frage("Hm")]))
    # Nie mehr als erlaubt (Boxen), Dateiinhalt zaehlt nicht, Bilder stoeren nicht
    box = [t for t in alle if t["function"]["name"] in {"wetter", "liste"}]
    assert _namen(w.auswahl(box, [frage("Klick mit der Maus"), _aufruf("maus")])) <= {"wetter", "liste", w.NACHLADEN}
    assert "maus" not in _namen(w.auswahl(alle, [frage("Hm\n\n[Angehaengte Datei]\nMaus klicken")]))
    assert "maus" in _namen(w.auswahl(alle, [{"role": "user", "content": [
        {"type": "text", "text": "Klick da"}, {"type": "image_url", "image_url": {"url": "x"}}]}]))
    assert "geladen" in w.nachladen("musik") and "gibt es nicht" in w.nachladen("quatsch")
    return True
