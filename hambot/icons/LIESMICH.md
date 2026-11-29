# Eigene Icons

Hier können eigene Icons für das Dashboard liegen, als PNG (am besten 64 × 64 Pixel). Sie sind absichtlich **nicht im
Repo**: Jeder legt seine eigenen hierher, Git lässt sie in Ruhe (`.gitignore`). Fehlt ein Bild, nimmt die Webseite ihr
eingebautes Icon. Nach dem Hochladen den Bot neu starten.

Der Bot sucht diese Namen:

| Datei | Wofür |
|---|---|
| `logo.png` | Logo der Webseite (oben links, Anmeldung, Tab im Browser) |
| `uebersicht.png`, `channels.png`, `spieleserver.png`, `musikbot.png`, `gruppen.png`, `statistik.png`, `aktivitaet.png`, `einstellungen.png`, `konten.png`, `konto.png` | Menü der Webseite |
| `admin.png`, `member.png`, `friends.png`, `dj.png`, `guest.png`, `bots.png` | Servergruppen, nach Teilen des Namens (admin, member, friend, dj, guest/gast, bot) |
| `afk.png`, `musikbot.png`, `upload.png`, `spieleserver.png`, `bots.png`, `channels.png` | Channels, nach Teilen des Namens (afk, musik/🎵, upload, spiele/game, bot, sonst channels) |
| `rang1.png` … `rang9.png` | Nur Vorlagen: Der Assistent der Ränge bietet sie zum Herunterladen an. TeamSpeak nimmt Icons nur bis **8 KB**. |

Die Abzeichen der Ränge kommen über den Assistenten unter **Bot → Ränge**: dort dieselben Dateien hochladen,
die du im TS-Programm als Icons hochgeladen hast. TeamSpeak erkennt ein Icon an der Prüfsumme der Datei.

`ts_<Nummer>.png` legt der Bot dabei selbst an. Die Nummer ist die Prüfsumme der Datei, genau die kennt auch
TeamSpeak. Bitte nicht löschen, sonst zeigt das Dashboard bei dem Rang kein Abzeichen mehr (im TeamSpeak bleibt es).
Dann im Assistenten mit **Icon ändern** wieder hochladen.
