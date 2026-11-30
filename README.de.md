# TS6Hambot

Ein Verwaltungs-Bot für **TeamSpeak-6-Server** mit Dashboard im Browser. Er spricht über die **Web Query** mit dem
Server und braucht nur Python 3.10 oder neuer (nur die Standardbibliothek, nichts zu installieren).

🇬🇧 [English](README.md)

> **Beta.** Rückmeldungen und Fehler gern in den Issues.

## Was er kann

- **Dashboard** mit Konten für dich und deine Freunde: wer online ist, Statistik, Aktivität, Channels und Gruppen
- **AFK-Mover**, **Begrüßung**, **Eigene Räume** (ein Knopf-Channel legt jedem einen Raum an), **Vorlage für neue Channels**
- **Ränge** nach Online-Zeit, mit Abzeichen, eingerichtet über einen Assistenten
- **Rechte wie bei Discord**: pro Gruppe, was sie darf, Rangfolge der Gruppen, Channel-Rechte in Klartext
- **Spieleserver**: Status-Channel, Starten, Neustarten, Stoppen per TeamSpeak oder Dashboard (Pterodactyl, Pelican,
  Kinetic oder eigenes Skript)
- **Musikbot-Regeln** und **Twitch-Meldungen**
- **Sicherheit**: geschützte Gruppen, eine Falle, die rauswirft, wer sie vergibt, Bremse bei der Anmeldung
- **Deutsch und Englisch**, pro Konto wählbar

## Installieren

Du brauchst einen TeamSpeak-6-Server mit eingeschalteter Web Query und ihrem API-Key. Ein Weg reicht:

### Docker Compose (TS-Server und Bot zusammen)

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git && cd TS6Hambot
cd install/docker && cp .env.example .env          # dort einen zufälligen TS_API_KEY eintragen (steht in der Datei)
docker compose up -d
docker compose logs hambot    # oben stehen Adresse und Einmal-Code
```

### Pterodactyl / Pelican

`install/pterodactyl/egg-ts6hambot.json` als Egg importieren, damit einen Server anlegen und **HAMBOT_REPO** auf dieses
Repo setzen. Starten: In der Konsole stehen Adresse und Einmal-Code. **Automatisch aktualisieren** (Standard an)
holt bei jedem Start die neueste Version.

### Einfach mit Python

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git && cd TS6Hambot
python start.py
```

## Erster Start

In der Konsole steht ein Block mit der Adresse des Dashboards und einem **Einmal-Code** (24 Stunden gültig).
Adresse öffnen, als `admin` mit dem Code anmelden, eigenes Passwort festlegen und der Einrichtung folgen. Der
Browser warnt einmal, weil der Bot sein Zertifikat selbst ausstellt: den Fingerabdruck aus der Konsole vergleichen.

Passwort vergessen? In der Bot-Konsole `reset-password admin` eingeben oder den Code per TeamSpeak schicken lassen
(*Mein Konto → Mit TeamSpeak verknüpfen*).

## Updates

Einmal am Tag sieht der Bot auf GitHub nach einer neuen Version (*Verwaltung → Verbindung*, abschaltbar). Gibt es
eine, steht im Dashboard und in der Konsole, wie es für deine Installation geht:

- **Docker:** `git pull`, dann in `install/docker`: `docker compose up -d --build`
- **Pterodactyl:** Server neu starten (mit *Automatisch aktualisieren*)
- **Python:** `git pull`, dann neu starten

Vor dem ersten Start einer neuen Version kopiert der Bot `manage.json` und `data.json` in den Ordner
`backups` (die 5 neuesten bleiben). Einstellungen, Konten, Online-Zeiten und Ränge sind nie im Repo, ein Update
fasst sie nicht an.

Version 1.0.1 nutzt englische Namen in `manage.json` und `data.json` und für die Dateien im Datenordner. Beim
ersten Start stellt der Bot ältere deutsche Namen selbst um (nach der Sicherung), Online-Zeiten, Ränge und Konten
bleiben. Pterodactyl-Eggs, die vor 1.0.1 importiert wurden, kopieren einen Ordner, den es nicht mehr gibt: das Egg
aus `install/pterodactyl` neu importieren.

## Deine Daten

| Datei | Inhalt |
|---|---|
| `manage.json` | Einstellungen, Konten (Passwörter nur als PBKDF2-Hash), API-Keys |
| `data.json` | Online-Zeiten, Ränge, offene Räume |
| `webseite_*.pem` | Zertifikat des Dashboards |
| `backups/` | Kopien vor Updates |

Nur der Benutzer des Bots kann sie lesen, sie stehen in `.gitignore`. Nicht weitergeben.

## Sprachen

Im Code stehen die englischen Texte. Andere Sprachen liegen in `languages/<code>.json`, der englische Text ist der
Schlüssel. Neue Sprache: `python tools/languages.py fr` legt `languages/fr.json` mit allen Texten an. `"_name"` setzen
und die rechte Seite übersetzen, `{Platzhalter}` so lassen. Ein zweiter Aufruf zeigt, was noch fehlt.

## Lizenz

[Open Software License 3.0](LICENSE) (OSL-3.0). Schriften: Inter und Inter Tight, SIL Open Font License
(`hambot/web/static/fonts`).
