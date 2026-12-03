# Änderungen

Was sich in jeder Version geändert hat, das Neueste oben. Das Dashboard zeigt diese Einträge auch: Klick unten im Menü
auf die Versionsnummer.

## 1.1.1 (Beta) · 2026-12-03

### Behoben
- Änderungen: die Seite dahinter scrollt nicht mehr mit, solange das Fenster offen ist.
- Änderungen: nach dem Öffnen über einen Link konnte die Seite nach dem Schließen gesperrt bleiben.
- Das Versions-Badge im README zeigte noch 1.0.1. Es wird jetzt aus der Versionsnummer des Bots erzeugt.

## 1.1.0 (Beta) · 2026-12-03

### Neu
- Heller Modus: unter Mein Konto → Darstellung System, Hell oder Dunkel wählen, für jedes Konto einzeln.
- Sonne/Mond-Knopf oben rechts auf jeder Seite: wechselt mit einem Klick zwischen hell und dunkel.
- Versionsnummer unten im Menü, nach einem Update mit dem Chip „Neu“ und diesen Änderungen.

### Verbessert
- Handy-Menü: ein echter Knopf für Screenreader, Esc schließt es, es geht auch ohne JavaScript.
- Die Knöpfe der Schnellauswahl brechen auf kleinen Bildschirmen um, breite Tabellen scrollen in ihrer Karte.
- Diagramm „Heute online“: Platz für die Beschriftung „jetzt“ und eine ruhigere Achse.
- Seitenleisten liegen auf mittelbreiten Bildschirmen über einer dunklen Ebene, statt die Karten zu quetschen.
- Das + zwischen den Rängen bleibt auf Touch-Bildschirmen sichtbar.
- Zahlenfelder mit Pfeilen nehmen 0.5 und 0,5, Felder für ganze Zahlen bleiben ganz.
- Ein kaputter Spieleserver hält nicht mehr den Status aller anderen auf.
- Die letzten deutschen Texte im Code lassen sich jetzt übersetzen.

### Sicherheit
- Passwörter: 12 bis 256 Zeichen, leicht zu erratende werden abgelehnt, gespeichert mit PBKDF2 (600.000 Runden).
  Ältere Passwörter werden bei der nächsten Anmeldung erneuert.
- Fehlversuche beim Anmelden sind pro Adresse und pro Konto begrenzt; Einmal-Codes sind gesalzen und gelten nur einmal.
- Konto löschen oder Passwort ändern meldet es überall ab. Startpasswörter müssen zuerst geändert werden.
- Freundes-Konten können keine Servergruppen vergeben, die den Server verändern dürfen.
- Formulare zählen nur, wenn sie vom Dashboard selbst kommen (Origin und Sec-Fetch-Site geprüft); zu große werden
  abgelehnt.
- manage.json und data.json werden sicher in einem Schritt gespeichert, ein Absturz hinterlässt keine halbe Datei.
- Gespeicherte API-Keys bleiben nur bei derselben Serveradresse.
- Spieleserver: die Suche im internen Netz läuft nur, wenn sie für diesen Server eingeschaltet ist.
- Unverschlüsselte Web-Query-Verbindungen gehen nur ins eigene Netz.
- Falle: ein Nickname kann keinem anderen mehr die Schuld zuschieben, ein Name wie der des Musikbots schützt nicht
  mehr, später angelegte Gruppen sind geschützt, und Ausschalten nimmt das Vergaberecht wieder zurück.
- Antworten von TS-Server, Twitch, GitHub und Spieleservern sind in der Größe begrenzt und werden geprüft.
- Kein Server-Kopf und keine Fehlerdetails für Besucher. HSTS nur, wenn es eingeschaltet ist.
- Pterodactyl-Egg: automatische Updates standardmäßig aus, sichereres Update-Skript.

### Danke
- An [Kaan Baha Sever](https://github.com/KaanBahaSever), der den Musikbot [Panda](https://github.com/KaanBahaSever/panda)
  macht, für das Sicherheits- und UI-Review, auf dem diese Version größtenteils beruht.

## 1.0.1 (Beta) · 2026-11-30

### Verbessert
- Code, Einstellungen und Daten haben jetzt englische Namen; Deutsch ist eine Übersetzung (languages/de.json). Ältere
  Einstellungen werden beim Start automatisch umbenannt, nach einer Sicherung.
- README mit Bildschirmfotos und einer Demo des Dashboards auf GitHub Pages.
- Durchgehend englische Texte im Dashboard, deutsche Reste übersetzt.

### Behoben
- Schriften, Links, die Seitenleisten ohne JavaScript öffnen, und ein paar Texte, die deutsch geblieben waren.

## 1.0.0 (Beta) · 2026-11-29

### Neu
- Erste öffentliche Version: Dashboard mit Übersicht, Statistik, Aktivität, Channels, Gruppen, Spieleservern, Musikbot,
  Funktionen (AFK, Willkommen, eigene Räume), Rängen, Twitch, Falle und Konten für Freunde.
