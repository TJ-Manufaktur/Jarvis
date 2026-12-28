"""Einkaufsliste (und andere Listen) teilen: als QR-Code zum Abscannen oder als Nachricht aufs Handy
(ueber die Home-Assistant-App, Dienst notify.mobile_app_...). Ohne Home Assistant bleibt der QR-Code."""

import re


def listen_text(name, eintraege):
    titel = {"einkauf": "Einkaufsliste", "todo": "To-do-Liste", "notizen": "Notizen"}.get(name, f"Liste {name}")
    return titel + ":\n" + "\n".join(f"- {e}" for e in eintraege)


def qr_bild(text, groesse=360):
    """PIL-Bild mit dem QR-Code. Handykamera zeigt den Text an (ohne App, ohne Internet)."""
    import qrcode

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(text[:1500])
    qr.make(fit=True)
    bild = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return bild.resize((groesse, groesse))


def handy_dienst(name):
    """'mobile_app_pixel_7' oder 'notify.mobile_app_pixel_7' -> 'mobile_app_pixel_7' (nur erlaubte Zeichen)."""
    name = (name or "").strip()
    if name.startswith("notify."):
        name = name[len("notify."):]
    return name if re.fullmatch(r"[a-z0-9_]{3,80}", name) else ""


def lokaler_befehl(text):
    """('teilen', {'liste': ..., 'wie': 'handy'|'qr'}) oder None."""
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", re.sub(r"[^a-z\- ]", " ", t)).strip()
    t = re.sub(r"^(?:hey |jarvis |bitte )+", "", t)
    m = re.fullmatch(r"(?:schick|schicke|sende|send)(?: mir| uns)? (?:die |meine |unsere )?(einkaufsliste|einkaufs-liste|to-do-liste|"
                     r"todo-liste|todo liste|to do liste|aufgabenliste|notizen|liste)(?: aufs| auf mein| an mein| zum)? ?(handy|telefon|smartphone)?",
                     t)
    if m:
        return "teilen", {"liste": _liste(m.group(1)), "wie": "handy"}
    m = re.fullmatch(r"(?:zeig|zeige)(?: mir)? (?:die |meine )?(einkaufsliste|to-do-liste|todo-liste|aufgabenliste|notizen|liste) "
                     r"(?:als )?(?:qr-code|qr code|qr)|(?:teil|teile)(?: mir)? (?:die |meine )?(einkaufsliste|to-do-liste|todo-liste|"
                     r"aufgabenliste|notizen|liste)", t)
    if m:
        return "teilen", {"liste": _liste(m.group(1) or m.group(2)), "wie": "qr"}
    return None


def _liste(wort):
    w = (wort or "").replace(" ", "-")
    if "einkauf" in w:
        return "einkauf"
    if "notiz" in w:
        return "notizen"
    if "to" in w or "aufgabe" in w:
        return "todo"
    return "einkauf"
