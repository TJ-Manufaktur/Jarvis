# Jarvis-Setup: Zugangscode pruefen und die neueste Version aus dem privaten GitHub-Projekt laden.
# Laeuft mit Windows PowerShell 5.1 (in jedem Windows 10/11 vorhanden).
# Exitcodes: 0 = ok, 2 = Code ungueltig/gesperrt, 3 = Netzwerk/GitHub-Fehler, 4 = keine Version vorhanden
param(
    [Parameter(Mandatory = $true)][ValidateSet("pruefen", "laden")][string]$Aktion,
    [Parameter(Mandatory = $true)][string]$CodeDatei,
    [Parameter(Mandatory = $true)][string]$Ziel,
    [Parameter(Mandatory = $true)][string]$Repo
)
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Net.Http

function Fehler([int]$Nummer, [string]$Text) {
    Set-Content -LiteralPath (Join-Path $Ziel "fehler.txt") -Value $Text -Encoding ASCII
    exit $Nummer
}

$code = ""
if (Test-Path -LiteralPath $CodeDatei) { $code = (Get-Content -LiteralPath $CodeDatei -Raw).Trim() }
if (-not $code) { Fehler 2 "Es wurde kein Zugangscode angegeben." }

$handler = New-Object System.Net.Http.HttpClientHandler
$handler.AllowAutoRedirect = $false          # Weiterleitung selbst folgen - ohne den Code mitzuschicken
$client = New-Object System.Net.Http.HttpClient($handler)
$client.Timeout = [TimeSpan]::FromMinutes(15)

function Anfrage([string]$Url, [string]$Accept, [bool]$MitCode) {
    $anfrage = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $Url)
    $anfrage.Headers.UserAgent.ParseAdd("Jarvis-Setup")
    $anfrage.Headers.Accept.ParseAdd($Accept)
    if ($MitCode) {
        $anfrage.Headers.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", $code)
        $anfrage.Headers.Add("X-GitHub-Api-Version", "2022-11-28")
    }
    try {
        return $client.SendAsync($anfrage, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
    } catch {
        Fehler 3 ("Keine Verbindung zu GitHub. Bitte Internetverbindung pruefen. (" + $_.Exception.Message + ")")
    }
}

# 1. Code pruefen: darf er das Update-Projekt sehen?
$antwort = Anfrage "https://api.github.com/repos/$Repo" "application/vnd.github+json" $true
$status = [int]$antwort.StatusCode
if ($status -eq 401 -or $status -eq 403 -or $status -eq 404) { Fehler 2 "Der Zugangscode ist ungueltig oder wurde gesperrt." }
if (-not $antwort.IsSuccessStatusCode) { Fehler 3 "GitHub meldet den Fehler $status. Bitte spaeter erneut versuchen." }
if ($Aktion -eq "pruefen") { exit 0 }

# 2. Neueste Version suchen
$antwort = Anfrage "https://api.github.com/repos/$Repo/releases/latest" "application/vnd.github+json" $true
if ([int]$antwort.StatusCode -eq 404) { Fehler 4 "Es ist noch keine Jarvis-Version veroeffentlicht." }
if (-not $antwort.IsSuccessStatusCode) { Fehler 3 ("GitHub meldet den Fehler " + [int]$antwort.StatusCode + ".") }
$release = $antwort.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json

# 3. Programm und Pruefsumme laden
foreach ($name in @("Jarvis-app.zip", "Jarvis-app.zip.sha256")) {
    $datei = $release.assets | Where-Object { $_.name -eq $name } | Select-Object -First 1
    if (-not $datei) { Fehler 4 "Die Datei $name fehlt in der neuesten Version." }
    $antwort = Anfrage $datei.url "application/octet-stream" $true
    $weiterleitungen = 0
    while ([int]$antwort.StatusCode -ge 300 -and [int]$antwort.StatusCode -lt 400 -and $weiterleitungen -lt 5) {
        $antwort = Anfrage $antwort.Headers.Location.AbsoluteUri "application/octet-stream" $false
        $weiterleitungen++
    }
    if (-not $antwort.IsSuccessStatusCode) { Fehler 3 ("Download von $name fehlgeschlagen (Fehler " + [int]$antwort.StatusCode + ").") }
    $strom = [System.IO.File]::Create((Join-Path $Ziel $name))
    try { $antwort.Content.CopyToAsync($strom).GetAwaiter().GetResult() } finally { $strom.Close() }
}
exit 0
