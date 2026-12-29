"""Test des Kern-Umbaus ohne KI, ohne Internet und ohne echten Neustart."""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import kern


def pruefen():
    alt_lad = os.environ.get("LOCALAPPDATA")
    alt_quelle = kern.quelle_ordner
    alt_meta = list(sys.meta_path)
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, kern._KernFinder)]   # laeuft evtl. selbst im Entwurf
    alt_umgebung = {k: os.environ.pop(k) for k in ("JARVIS_KERN_PFAD", "JARVIS_KERN_AUS") if k in os.environ}
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LOCALAPPDATA"] = tmp
        quelle = Path(tmp) / "quelle"
        quelle.mkdir()
        (quelle / "rechner_kt.py").write_text('def gruss():\n    return "Hallo"\n\n\ndef zahl():\n    return 1\n',
                                              encoding="utf-8")
        (quelle / "updater.py").write_text("X = 1\n", encoding="utf-8")
        (quelle / "CLAUDE.md").write_text("# Bauplan\n", encoding="utf-8")
        kern.quelle_ordner = lambda: quelle
        try:
            v = "9.9.9-test"
            dateien = kern.aktuelle_dateien(v)
            # Ersetzungen: genau einmal, geschuetzte Dateien tabu, neue Dateien moeglich
            neu, ge = kern.anwenden(dateien, [{"datei": "rechner_kt.py", "alt": 'return "Hallo"', "neu": 'return "Servus"'}])
            assert 'return "Servus"' in neu["rechner_kt.py"] and ge == {"rechner_kt.py"}
            for falsch in ([{"datei": "rechner_kt.py", "alt": "return", "neu": "x"}],          # kommt mehrfach vor
                           [{"datei": "rechner_kt.py", "alt": "gibtsnicht", "neu": "x"}],
                           [{"datei": "updater.py", "alt": "X = 1", "neu": "X = 2"}],             # geschuetzt
                           [{"datei": "../boese.txt", "neu_datei": "x"}]):
                try:
                    kern.anwenden(dateien, falsch)
                    raise AssertionError(f"haette abgelehnt werden muessen: {falsch}")
                except kern.AenderungsFehler:
                    pass
            assert "neu_kt.py" in kern.anwenden(dateien, [{"datei": "neu_kt.py", "neu_datei": "A = 1\n"}])[0]
            assert kern.json_aus('Klar:\n```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
            assert "    2|" in kern.ausschnitte(dateien["rechner_kt.py"], ['return "Hallo"'])

            # Ablauf mit nachgebauter KI: erste Antwort falsch (Stelle gibt es nicht), zweite richtig
            antworten = [
                json.dumps({"dateien": ["rechner_kt.py"], "suchbegriffe": ["def gruss"]}),
                json.dumps({"zusammenfassung": "x", "aenderungen": [{"datei": "rechner_kt.py", "alt": "gibtsnicht", "neu": ""}]}),
                "```json\n" + json.dumps({"zusammenfassung": "Gruss lautet jetzt Servus", "aenderungen": [
                    {"datei": "rechner_kt.py", "alt": 'return "Hallo"', "neu": 'return "Servus"'}]}) + "\n```"]
            gesehen = []

            def ki(nachrichten):
                gesehen.append(nachrichten[-1]["content"])
                return antworten.pop(0)

            geprueft = []

            def pruefen_fake(ordner):
                geprueft.append(sorted(p.name for p in Path(ordner).glob("*.py")))
                return True, "OK\\nBESTANDEN"

            ok, text = kern.umbauen(ki, v, "Begruessung soll Servus sagen", pruefen=pruefen_fake)
            assert ok and "Servus" in text, text
            assert "Bauplan" in gesehen[0] and "updater.py" in gesehen[0]          # Plan sieht CLAUDE.md und Dateien
            assert "gibtsnicht" in gesehen[2] or "nicht" in gesehen[2]            # Fehler ging an die KI zurueck
            assert geprueft == [["rechner_kt.py"]]
            assert kern.ist_aktiv(v) and kern.geaenderte_dateien(v) == ["rechner_kt.py"]
            assert 'return "Servus"' in kern.aktuelle_dateien(v)["rechner_kt.py"]

            # Laden: geaenderte Datei hat Vorrang vor dem Original
            sys.path.insert(0, str(quelle))
            sys.modules.pop("rechner_kt", None)
            ordner = kern.umleiten(v)
            assert ordner and importlib.import_module("rechner_kt").gruss() == "Servus"
            sys.path.remove(str(quelle))

            # Absturzschutz: zwei Starts ohne "ok" -> beim naechsten Start zurueck zum Original
            kern.start_ok(v)
            kern.start_merken(v)
            kern.start_merken(v)
            sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, kern._KernFinder)]
            assert kern.umleiten(v) is None and not kern.ist_aktiv(v)
            assert "zweimal" in kern.hinweis_abholen(v) and kern.hinweis_abholen(v) == ""

            # Zuruecksetzen und Abschalten per Umgebungsvariable
            kern.aktivieren(v, kern.basis(v) / "entwurf", "nochmal")
            assert kern.ist_aktiv(v)
            os.environ["JARVIS_KERN_AUS"] = "1"
            assert kern.umleiten(v) is None
            del os.environ["JARVIS_KERN_AUS"]
            kern.zuruecksetzen(v)
            assert not kern.ist_aktiv(v) and kern.geaenderte_dateien(v) == []
            assert "AKTIVIERT" in (kern.basis(v) / "verlauf.txt").read_text(encoding="utf-8")

            # Abbruch der KI wird sauber gemeldet
            ok, text = kern.umbauen(lambda n: json.dumps({"abbruch": "geht nicht ohne neue Hardware"}), v, "Mach Kaffee fuer mich")
            assert not ok and "Hardware" in text
            assert kern.syntax_pruefen(quelle) == []
        finally:
            kern.quelle_ordner = alt_quelle
            sys.meta_path[:] = alt_meta
            sys.modules.pop("rechner_kt", None)
            if alt_lad is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = alt_lad
            os.environ.update(alt_umgebung)
    return True


if __name__ == "__main__":
    print("BESTANDEN" if pruefen() else "FEHLER")
