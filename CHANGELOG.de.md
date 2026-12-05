# Änderungen

Was sich in jeder Version geändert hat, das Neueste oben. Das Dashboard zeigt diese Einträge auch: Klick unten im Menü
auf die Versionsnummer.

## 1.2.0 (Beta) · 2026-12-05

### Neu
- Theme für den TeamSpeak-6-Client: [Hambot Aurora](https://github.com/NennMichSchinken/TS6Hambot/tree/main/theme) bringt den Look des Dashboards
  in TeamSpeak, mit dunklen Flächen, dem Punkteraster und einer sanften Aurora in sechs Akzentfarben.
  `hambot-aurora-theme.zip` gibt es in der [Release auf GitHub](https://github.com/NennMichSchinken/TS6Hambot/releases/latest).
- Übersetzen ohne Python: `languages/template.json` enthält alle Texte mit leeren Anführungszeichen und eine kurze
  Anleitung. Herunterladen, nach der Sprache umbenennen (z. B. `fr.json`), in einem einfachen Texteditor ausfüllen
  und als Issue oder Pull Request schicken.

### Verbessert
- Sprachdateien sind nach Seiten in Menü-Reihenfolge gruppiert (Menü, Channels, Gruppen, Spieleserver, …), mit
  einer kurzen Anleitung oben und allen Übersetzungen in derselben Spalte. So sieht man leicht, was noch fehlt.
- `python tools/languages.py <code>` zählt die fehlenden Texte pro Seite und zeigt bei einem fehlenden Komma oder
  Anführungszeichen die Zeile, statt eine kaputte Datei zu überschreiben. Die Datei wird erst geschrieben, wenn sie
  vollständig ist, und jede Übersetzung, die wegfällt, weil der Code ihren englischen Text nicht mehr hat, wird
  aufgelistet.

### Sicherheit
- Übersetzungen kommen jetzt auch von außen, deshalb wird jede vor dem Einsatz geprüft: Sie darf nur die
  `{Platzhalter}` des englischen Texts nutzen, ohne eigene Attribute, Schlüssel oder Formate (damit hätte man
  Einstellungen auslesen oder riesige Texte bauen können), und keine zusätzlichen `<` `>` `"` `'`, die einen Tag
  öffnen oder ein Attribut beenden könnten. Ein gerader Apostroph wird zu ’. Eine Übersetzung, die nicht passt oder
  beim Einsetzen scheitert, erscheint auf Englisch.
- Eine kaputte Sprachdatei wird übersprungen, die Konsole nennt Zeile und Spalte. Ebenso eine, die größer als 2 MB
  oder zu tief verschachtelt ist, statt den Bot anzuhalten.

## 1.1.2 (Beta) · 2026-12-03

### Neu
- Musikbot-Seite: sagt jetzt, dass TS6Hambot keinen eigenen Musikbot mitbringt und nur auf den auf deinem Server
  aufpasst. Ohne Musikbot gibt es eine Einrichtungs-Karte statt leerer Status-Karten.
- Empfohlener Musikbot: [Panda](https://github.com/KaanBahaSever/panda) von Kaan Baha Sever, mit den Schritten zum
  Einrichten. TS6Hambot verlinkt nur auf Panda und steuert ihn nie, die Musik bleibt in Panda.

### Sicherheit
- Panel- und Skript-Keys gehen nur noch an geprüfte Adressen: https mit Hostnamen, kein `user:passwort@`, keine
  Link-Local- oder Cloud-Metadaten-Adressen (`169.254.x`, `fe80::`, Alibaba, Azure, AWS-IPv6), kein `0.x` und kein
  Multicast, auch nicht versteckt in einer IPv6-Adresse. Das eigene Netz und dieser Rechner bleiben erlaubt, dort
  laufen Panels oft.
- Der Bot verbindet sich genau mit der geprüften Adresse, der Name kann also nicht eine Sekunde später woanders
  hinzeigen (DNS-Rebinding). Ein Name, der sich nicht finden lässt, ist jetzt ein Fehler, statt trotzdem versucht zu
  werden.
- Server-IDs von Panels werden geprüft, bevor sie in die Adresse kommen. Solche Fehler in der Einrichtung sagen jetzt,
  was falsch ist, statt „hat nicht geantwortet“.

### Behoben
- Musikbot-Seite: Ein Admin sah „Ein Admin kann ihn hier einrichten.“, solange der Bot nicht mit dem TS-Server
  verbunden war.

### Danke
- An [Kaan Baha Sever](https://github.com/KaanBahaSever) für die Erlaubnis, Panda hier zu empfehlen.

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
