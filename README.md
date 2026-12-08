# Horwin – Home Assistant Integration (inoffiziell)

Diese inoffizielle Home-Assistant-Integration liest die Fahrzeugdaten eines
**Horwin SK1** (und vermutlich weiterer Horwin-E-Mopeds/-Motorräder) über die
Horwin-Cloud-API aus – derselben API, die auch die offizielle "Horwin"-App
verwendet.

Sie wurde durch Analyse der offiziellen Android-App (v2.0.6) erstellt, um die
eigenen Fahrzeugdaten in der privaten Home-Assistant-Instanz sichtbar zu
machen. Es handelt sich um kein offizielles Horwin-Produkt und steht in
keiner Verbindung zu Horwin.

> [!IMPORTANT]
> **Dies ist ein reines KI-Reverse-Engineering-Projekt.** Der komplette Code
> dieser Integration – inklusive der Analyse des Netzwerkprotokolls der
> offiziellen App (Login-Verschlüsselung, Request-Signierung,
> Steuerbefehls-Verschlüsselung) – wurde von [Claude](https://claude.com)
> (Anthropic) erstellt, auf Basis einer Dekompilierung der offiziellen
> Horwin-App durch den Repo-Besitzer. Es gab keine Dokumentation oder
> Mitwirkung von Horwin. Entsprechend: **keine Garantie auf Korrektheit oder
> Funktionsfähigkeit**, Nutzung auf eigene Verantwortung, und Vorsicht bei
> der Weitergabe von Zugangsdaten/Fahrzeugsteuerung an ein nicht von Horwin
> geprüftes Stück Software.
>
> **Funktioniert nur bei direktem Zugriff auf Home Assistant, nicht hinter
> einem Reverse-Proxy** (z. B. nginx) mit Unterpfad. Der einmalige
> Geräte-Captcha-Schritt bei der Einrichtung liefert eine eigene kleine
> HTML-Seite über einen root-relativen Pfad (`/api/horwin/...`) aus – unter
> einem Proxy-Unterpfad (z. B. `https://domain.tld/homeassistant/...`)
> bricht dieser Pfad. Für die Ersteinrichtung also direkt auf die
> HA-Adresse (z. B. `http://homeassistant.local:8123`) zugreifen; danach
> läuft der normale Betrieb (Sensoren, Steuerung) auch über einen Proxy
> völlig normal weiter.

## Voraussetzungen

1. **Das Moped muss bereits in der offiziellen Horwin-App mit deinem Konto
   verbunden sein.** Dazu brauchst du die lange Fahrgestellnummer (VIN)
   unter dem Sitz – das ist genau der Schritt, den du eingangs erwähnt hast.
   Diese Bindung muss einmalig in der App erfolgen; die Home-Assistant-
   Integration selbst braucht die VIN **nicht**, sondern fragt nach dem
   Login einfach alle an deinem Konto hängenden Fahrzeuge ab.
2. Ein Horwin-App-Konto (E-Mail/Telefonnummer + Passwort).
3. Home Assistant 2024.4 oder neuer.

## Installation über HACS

1. HACS öffnen → "Integrationen" → Menü (⋮) → "Benutzerdefinierte
   Repositories".
2. `https://github.com/schu-r/ha-horwin` eintragen, Kategorie "Integration"
   wählen.
3. "Horwin" installieren und Home Assistant neu starten.

### Manuelle Installation (einfachste Alternative, kein GitHub nötig)

Den Ordner `custom_components/horwin` einfach direkt in das
`custom_components`-Verzeichnis deiner Home-Assistant-Konfiguration kopieren
und Home Assistant neu starten. Das funktioniert genauso gut wie über HACS,
nur ohne automatische Update-Benachrichtigungen.

## Einrichtung

Einstellungen → Geräte & Dienste → Integration hinzufügen → "Horwin" suchen.
Anmeldedaten (E-Mail/Telefon + Passwort) eingeben und die Region wählen
(Standard: EU). Danach werden alle an deinem Konto gebundenen Fahrzeuge
automatisch als Geräte angelegt.

## Logo

Das Horwin-App-Icon ist unter `custom_components/horwin/brand/` hinterlegt und
wird ab Home Assistant 2026.3 automatisch als Icon der Integration (z. B.
unter Einstellungen → Geräte & Dienste) angezeigt – ohne Eintrag im
zentralen `home-assistant/brands`-Repo. Auf älteren HA-Versionen wird
stattdessen das generische Platzhalter-Icon angezeigt, das ist unkritisch.
`icon.png`/`logo.png` im Repo-Root dienen zusätzlich der Anzeige in der
HACS-Store-Übersicht.

## Was wird angelegt?

Pro Fahrzeug:

| Entität | Typ | Beschreibung |
|---|---|---|
| Akku | Sensor | Ladestand in % |
| Reichweite | Sensor | Geschätzte Restreichweite in km |
| Lädt | Binärsensor | Ob das Fahrzeug aktuell lädt |
| Eingeschaltet | Binärsensor | Haupt-Power-Status |
| Standort | device_tracker | Letzte bekannte GPS-Position |
| Ein/Aus | Switch | Hauptschalter (Motor/Verriegelung) |
| Sitzbox-Verriegelung | Switch | Sitzbox ver-/entriegeln (Status wird aus der API gelesen) |
| Hupe | Button | Hupt einmal |
| Lichthupe | Button | Blinkt mit dem Licht |
| Strecke heute / Fahrstatus / Sitzbox-Status | Sensor (deaktiviert) | Zusätzliche Diagnosedaten, standardmäßig deaktiviert |

Die Daten werden alle 2 Minuten abgefragt (`cloud_polling`).

## Wie funktioniert das technisch?

Die App kommuniziert ausschließlich mit Horwins Cloud-Gateway
(`fdt-gateway-customer-eu.horwincloud.com`), nicht direkt per Bluetooth mit
dem Fahrzeug. Jede Anfrage wird mit einem HMAC-ähnlichen SHA-256-Verfahren
signiert, der Login erfolgt mit RSA-verschlüsseltem Passwort, und
Steuerbefehle (Hupe, Verriegelung, …) werden zusätzlich AES-verschlüsselt an
die API gesendet. Diese Integration bildet exakt dieses Verfahren nach, so
wie es auch einige bekannte inoffizielle Fahrzeug-Integrationen (z. B. für
andere E-Fahrzeug-/Scooter-Marken) in der Home-Assistant-Community tun.

## Bekannte Einschränkungen

- **Inoffiziell:** Ändert Horwin die API, kann die Integration ohne
  Vorwarnung aufhören zu funktionieren.
- **Captcha-Schutz beim Login (einmalig pro Gerät):** Meldet sich ein
  bislang unbekanntes `device_uid` zum ersten Mal an, verlangt Horwins
  Backend ein Puzzle-Captcha ("Graphical captcha"). Die Integration
  erzeugt beim Einrichten eine feste `device_uid` und speichert sie dauerhaft
  im Config-Entry, sodass dieser Schritt wirklich nur einmal nötig ist. Der
  Dialog verlinkt dafür einen "Puzzle-Löser" mit echtem Schieberegler – siehe
  den Proxy-Hinweis ganz oben, warum dieser Link direkt (nicht über einen
  Reverse-Proxy) geöffnet werden muss.
- Getestet wurde die Logik der Verschlüsselung/Signierung isoliert
  (Unit-Checks); die Feldzuordnung für Akku/Reichweite/Standort wurde gegen
  echte Live-Daten abgeglichen und korrigiert. Bei weiteren Abweichungen zur
  App bitte die Log-Ausgabe (Einstellungen → System → Protokolle) prüfen.

## Haftungsausschluss

Diese Integration ist ein privates, inoffizielles Projekt. Nutzung auf
eigene Verantwortung und nur für Fahrzeuge/Konten, die dir gehören.
