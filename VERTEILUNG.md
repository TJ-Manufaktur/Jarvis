# Jarvis nur auf Einladung verteilen

Jarvis wird über ein privates GitHub-Projekt verteilt. Jede eingeladene Person bekommt einen eigenen Zugangscode.
Das Setup fragt einmal danach, Updates laufen danach automatisch. Codes lassen sich einzeln sperren.

## Einmalig einrichten

**1. Update-Projekt anlegen**
GitHub → oben rechts „+“ → **New repository**
- Owner: TJ-Manufaktur, Name: `Jarvis-Updates`
- **Private**
- Haken bei **Add a README file** (das Projekt darf nicht leer sein)

**2. Schlüssel für den Bau erstellen** (damit GitHub neue Versionen dort ablegen darf)
Profilbild → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token
- Name: `Jarvis Bau`, Expiration: No expiration
- Resource owner: TJ-Manufaktur
- Repository access: Only select repositories → **Jarvis-Updates**
- Permissions → Repository permissions → **Contents: Read and write**
- Generate token, Code kopieren

**3. Schlüssel im Jarvis-Projekt hinterlegen**
Projekt `Jarvis` → Settings → Secrets and variables → Actions → **New repository secret**
- Name: `UPDATES_TOKEN`
- Secret: den Code aus Schritt 2 einfügen → Add secret

**4. Erste Version ins Update-Projekt bringen**
Projekt `Jarvis` → Actions → **Release** → Run workflow. Nach ca. 10 Minuten liegt die aktuelle Version in
`Jarvis-Updates` unter Releases. Ab jetzt landet jede neue Version automatisch dort.

**5. Deinen eigenen Code erstellen und eintragen**
Wie unten bei „Code für eine Person“ einen Code für dich anlegen. In Jarvis: Einstellungen →
„Zugangscode für Updates“ → einfügen → Prüfen + speichern. Das Gleiche bei allen, die Jarvis schon haben.

**6. Jarvis-Projekt auf privat stellen**
Projekt `Jarvis` → Settings → General → ganz unten „Danger Zone“ → **Change visibility** → Private.
Erst machen, wenn alle bisherigen Nutzer ihren Code eingetragen haben, sonst bekommen sie keine Updates mehr.

## Code für eine Person

Profilbild → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token
- Name: Name der Person, z. B. `Jarvis – Max`
- Expiration: No expiration
- Resource owner: TJ-Manufaktur
- Repository access: Only select repositories → **Jarvis-Updates**
- Permissions → Repository permissions → **Contents: Read-only**
- Generate token. Der Code (`github_pat_…`) wird nur einmal angezeigt.

Weitergeben: `Jarvis-Setup.exe` aus `Jarvis-Updates` → Releases herunterladen (du bist dort angemeldet) und
zusammen mit dem Code an die Person geben. Das Setup ohne gültigen Code ist nutzlos.

**Sperren:** In der Liste „Fine-grained tokens“ den Code mit dem Namen anklicken → Delete.

## Hinweise
- Ist TJ-Manufaktur eine Organisation, müssen fein abgestimmte Tokens in den Organisations-Einstellungen
  (Personal access tokens) erlaubt sein. Dort gilt standardmäßig ein Ablauf nach höchstens 366 Tagen.
- Codes nie in einen Chat mit einer KI oder in Jarvis' Gesprächen eingeben, nur ins Setup oder in die Einstellungen.
- Ohne `UPDATES_TOKEN` baut GitHub wie früher öffentlich im Projekt `Jarvis`.
