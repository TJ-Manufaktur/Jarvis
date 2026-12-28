"""Tests fuer ablage, teilen, sichern, waechter, datenschutz, spracherkennung (ohne Download) und updater.versionen."""
import hashlib
import io
import json
import os
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

import ablage
import datenschutz
import sichern
import spracherkennung
import teilen
import updater
import waechter


def ablage_pruefen(ordner):
    erwartet = {
        "Merk dir, der Ersatzschlüssel liegt in der Schublade im Flur": ("merken", {"ding": "der Ersatzschlüssel", "ort": "in der Schublade im Flur"}),
        "Ich habe den Pass in den Safe gelegt": ("merken", {"ding": "den Pass", "ort": "in den Safe"}),
        "Wo ist der Ersatzschlüssel?": ("suchen", {"ding": "der Ersatzschlüssel"}),
        "Wo habe ich den Pass hingelegt?": ("suchen", {"ding": "den Pass"}),
        "Vergiss, wo der Pass liegt": ("vergessen", {"ding": "der Pass"}),
        "Wo ist es": None, "Wie wird das Wetter": None,
    }
    for satz, soll in erwartet.items():
        assert ablage.lokaler_befehl(satz) == soll, (satz, ablage.lokaler_befehl(satz))
    a = ablage.Ablage(ordner)
    assert a.ausfuehren("merken", {"ding": "der Ersatzschlüssel", "ort": "in der Schublade"}) == \
        "Gemerkt: der Ersatzschlüssel liegt in der Schublade."
    assert a.ausfuehren("suchen", {"ding": "Ersatzschlüssel"}) == "Der Ersatzschlüssel liegt in der Schublade."
    assert "nicht gesagt" in a.ausfuehren("suchen", {"ding": "die Brille"})
    assert "nicht gesagt" in a.ausfuehren("suchen", {"ding": "Ersatzschlüssel"}, profil="lisa")     # pro Profil getrennt
    assert a.ausfuehren("vergessen", {"ding": "den Ersatzschlüssel"}) == "Vergessen: der Ersatzschlüssel."
    assert a.anzahl() == 0


def teilen_pruefen():
    assert teilen.lokaler_befehl("Schick mir die Einkaufsliste aufs Handy") == ("teilen", {"liste": "einkauf", "wie": "handy"})
    assert teilen.lokaler_befehl("Zeig die Einkaufsliste als QR-Code") == ("teilen", {"liste": "einkauf", "wie": "qr"})
    assert teilen.lokaler_befehl("Teile die To-do-Liste") == ("teilen", {"liste": "todo", "wie": "qr"})
    assert teilen.lokaler_befehl("Was steht auf der Einkaufsliste") is None
    assert teilen.handy_dienst("notify.mobile_app_pixel_7") == "mobile_app_pixel_7" and teilen.handy_dienst("../x") == ""
    text = teilen.listen_text("einkauf", ["Milch", "Eier"])
    assert text == "Einkaufsliste:\n- Milch\n- Eier"
    assert teilen.qr_bild(text).size == (360, 360)


def sichern_pruefen(ordner):
    o = Path(ordner)
    daten, skills = o / "daten", o / "Skills"
    (skills / "wetter2").mkdir(parents=True)
    (skills / "wetter2" / "skill.py").write_text("WERKZEUGE = []")
    daten.mkdir()
    (daten / "listen.json").write_text(json.dumps({"einkauf": ["Milch"]}))
    (daten / "ablage.json").write_text("{}")
    (daten / "spotify_token.json").write_text("GEHEIM")
    (daten / "gedaechtnis_lisa.json").write_text("[]")
    cfg, mem = o / "cfg.json", o / "mem.json"
    cfg.write_text(json.dumps({"anrede": "Tom", "api_key": "sk-geheim", "routinen": "Gute Nacht: x"}))
    mem.write_text(json.dumps([{"fakt": "mag Pizza"}]))
    pfad, inhalt = sichern.sichern(o / "s.zip", daten, cfg, mem, skills, version="1.16.0")
    with zipfile.ZipFile(pfad) as z:
        namen = set(z.namelist())
        einst = json.loads(z.read("einstellungen.json"))
    assert "daten/spotify_token.json" not in namen and "daten/listen.json" in namen and "skills/wetter2/skill.py" in namen
    assert "api_key" not in einst and einst["anrede"] == "Tom"
    assert sichern.pruefen(pfad)["version"] == "1.16.0"
    # neuer PC: leer, aber mit eingetragenem Schluessel
    neu = o / "neu"
    (neu / "daten").mkdir(parents=True)
    cfg2, mem2 = neu / "cfg.json", neu / "mem.json"
    cfg2.write_text(json.dumps({"api_key": "sk-neu"}))
    sichern.wiederherstellen(pfad, neu / "daten", cfg2, mem2, neu / "Skills", vorher_sichern_nach=neu / "vorher.zip")
    eingespielt = json.loads(cfg2.read_text())
    assert eingespielt["anrede"] == "Tom" and eingespielt["api_key"] == "sk-neu"
    assert json.loads((neu / "daten" / "listen.json").read_text()) == {"einkauf": ["Milch"]}
    assert (neu / "Skills" / "wetter2" / "skill.py").exists() and (neu / "vorher.zip").exists()
    # boese ZIP: Pfad nach draussen
    with zipfile.ZipFile(o / "boese.zip", "w") as z:
        z.writestr("sicherung.json", json.dumps({"format": sichern.FORMAT}))
        z.writestr("../../boese.txt", "x")
    try:
        sichern.pruefen(o / "boese.zip")
        raise AssertionError("boese Sicherung nicht erkannt")
    except ValueError:
        pass


def waechter_pruefen(ordner):
    o = Path(ordner)
    waechter.gestartet(o)
    berichte, starts = [], []
    # 1) Prozess weg, nicht sauber beendet -> Bericht + Neustart
    grund = waechter.schleife(o, 2 ** 22 + 12345, berichte.append, lambda: starts.append(1), takt=0.05)
    assert grund == "abgestuerzt" and berichte == ["abgestuerzt"] and starts == [1], (grund, berichte)
    assert "abgestuerzt" in waechter.absturz_meldung_holen(o) and waechter.absturz_meldung_holen(o) is None
    # 2) sauber beendet -> nichts tun
    waechter.sauber_beendet(o)
    assert waechter.schleife(o, os.getpid(), berichte.append, None, takt=0.05) == "sauber"
    # 3) laeuft, Herzschlag frisch -> weiter
    waechter.gestartet(o)
    assert waechter.schleife(o, os.getpid(), None, None, takt=0.05, einmal=True) == "laeuft"
    # 4) zu oft: nach 3 Neustarts in 15 Minuten ist Schluss
    (o / waechter.NEUSTARTS).write_text(json.dumps([time.time()] * 3))
    assert waechter.schleife(o, 2 ** 22 + 12346, None, None, takt=0.05) == "zu oft"


def datenschutz_pruefen(ordner):
    o = Path(ordner) / "ds"
    o.mkdir()
    mem = o / "mem.json"
    mem.write_text(json.dumps([{"fakt": "a"}, {"fakt": "b"}]))
    (o / "listen.json").write_text(json.dumps({"einkauf": ["Milch", "Eier"]}))
    (o / "spotify_token.json").write_text("{}")
    kat = {k["id"]: k for k in datenschutz.lokale_daten(o, mem, {"routinen": "x"})}
    assert kat["gedaechtnis"]["umfang"] == "2 Eintraege" and kat["listen"]["umfang"] == "2 Eintraege"
    assert kat["anmeldungen"]["umfang"] == "1 Zugang" and "einstellungen" in kat and "boxen" not in kat
    zeilen = datenschutz.ins_internet({"anbieter": "gemini", "stt_stufe": "genau"})
    assert "Google Gemini" in zeilen[0] and "verlassen den PC nicht" in zeilen[1]


def stt_pruefen(ordner):
    basis = Path(ordner) / "modelle"
    assert not spracherkennung.vorhanden(basis, "klein") and spracherkennung.vorhanden(basis, "google")
    m = spracherkennung.rechner_messen()
    assert m["vorschlag"] in spracherkennung.STUFEN and m["gflops"] > 0
    # Download-Weg mit einem kleinen Test-Archiv (echte Pruefsummen-Kontrolle)
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode="w:bz2") as tar:
        for name in ("base-encoder.int8.onnx", "base-decoder.int8.onnx", "base-tokens.txt", "base-encoder.onnx"):
            daten = name.encode()
            info = tarfile.TarInfo(f"sherpa-onnx-whisper-base/{name}")
            info.size = len(daten)
            tar.addfile(info, io.BytesIO(daten))
    archiv = puffer.getvalue()

    class Antwort:
        headers = {"Content-Length": str(len(archiv))}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, n):
            yield archiv

    class Netz:
        def get(self, url, stream=True, timeout=None):
            return Antwort()

    alt = dict(spracherkennung.STUFEN["klein"])
    try:
        spracherkennung.STUFEN["klein"]["sha256"] = "0" * 64
        try:
            spracherkennung.laden(basis, "klein", http=Netz())
            raise AssertionError("falsche Pruefsumme nicht erkannt")
        except RuntimeError:
            pass
        spracherkennung.STUFEN["klein"]["sha256"] = hashlib.sha256(archiv).hexdigest()
        spracherkennung.laden(basis, "klein", http=Netz())
        assert spracherkennung.vorhanden(basis, "klein")
        assert not (spracherkennung.ordner(basis, "klein") / "base-encoder.onnx").exists()     # nur die int8-Dateien
    finally:
        spracherkennung.STUFEN["klein"] = alt
    try:
        spracherkennung.erkennen(b"\x00\x00" * 16000, basis, "klein")
        raise AssertionError("Stille nicht erkannt")
    except ValueError:
        pass


def updater_pruefen():
    alt_get, alt_code = updater._get, updater.code_lesen
    try:
        updater.code_lesen = lambda: ""
        updater._get = lambda url, v, timeout=20: json.dumps([
            {"tag_name": "v1.16.0", "assets": [{"name": "Jarvis-app.zip", "browser_download_url": "z16"},
                                               {"name": "Jarvis-app.zip.sha256", "browser_download_url": "s16"}]},
            {"tag_name": "v1.15.0", "published_at": "2026-12-28T17:56:46Z",
             "assets": [{"name": "Jarvis-app.zip", "browser_download_url": "z15"},
                        {"name": "Jarvis-app.zip.sha256", "browser_download_url": "s15"}]},
            {"tag_name": "v1.14.1", "assets": [{"name": "Jarvis-Setup.exe", "browser_download_url": "x"}]},
            {"tag_name": "v1.14.0", "draft": True, "assets": []}]).encode()
        liste = updater.versionen("1.16.0")
        assert [e["version"] for e in liste] == ["1.15.0"] and liste[0]["zip_url"] == "z15" and liste[0]["datum"] == "2026-12-28"
        # Beta-Kanal: Versionen vergleichen und die neueste Vorabversion finden
        assert updater._v("1.17.0-beta.1") > updater._v("1.16.0") and updater._v("1.17.0") > updater._v("1.17.0-beta.9")
        assert updater._v("1.17.0-beta.2") > updater._v("1.17.0-beta.1") and updater._v("v1.16.0") == updater._v("1.16.0")
        beta_liste = [
            {"tag_name": "v1.17.0-beta.2", "prerelease": True,
             "assets": [{"name": "Jarvis-app.zip", "browser_download_url": "zb2"},
                        {"name": "Jarvis-app.zip.sha256", "browser_download_url": "sb2"},
                        {"name": "Jarvis-Setup.exe", "browser_download_url": "setup-b2"}]},
            {"tag_name": "v1.16.0", "assets": [{"name": "Jarvis-app.zip", "browser_download_url": "z16"},
                                               {"name": "Jarvis-app.zip.sha256", "browser_download_url": "s16"},
                                               {"name": "Jarvis-Setup.exe", "browser_download_url": "setup16"}]}]
        updater._get = lambda url, v, timeout=20: json.dumps(beta_liste).encode()
        info = updater.check_beta("1.16.0")
        assert info["available"] and info["beta"] and info["latest"] == "1.17.0-beta.2" and info["zip"]["zip_url"] == "zb2", info
        assert not updater.check_beta("1.17.0-beta.2")["available"]
        beta_liste.insert(0, {"tag_name": "v1.17.0", "assets": beta_liste[1]["assets"][:2] + [
            {"name": "Jarvis-Setup.exe", "browser_download_url": "setup17"}]})
        info = updater.check_beta("1.17.0-beta.2")
        assert info["available"] and not info["beta"] and info["setup_url"] == "setup17", info      # fertige Version ueber Installer
    finally:
        updater._get, updater.code_lesen = alt_get, alt_code


def pruefen():
    with tempfile.TemporaryDirectory() as ordner:
        ablage_pruefen(ordner)
        teilen_pruefen()
        sichern_pruefen(ordner)
        waechter_pruefen(ordner)
        datenschutz_pruefen(ordner)
        stt_pruefen(ordner)
        updater_pruefen()
    return True


if __name__ == "__main__":
    pruefen()
    print("Extras-Test BESTANDEN")
