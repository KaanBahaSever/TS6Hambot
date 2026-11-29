#!/usr/bin/env python3
"""
Verwaltungs-Bot für den TeamSpeak-6-Server auf Kinetic Hosting (Pterodactyl, Python-Egg).

Der Bot spricht über die Web Query (HTTP mit API-Key) mit dem TS-Server und
  1. schiebt inaktive Leute in den AFK-Channel und holt sie zurück, wenn sie wieder da sind,
  2. schiebt den Musikbot zurück in seinen Heimat-Channel, wenn er allein ist oder nichts spielt,
  3. begrüßt jeden, der auf den Server kommt, mit einer privaten Nachricht,
  4. zeigt Spieleserver (Enshrouded und andere Steam-Spiele, Minecraft) mit Spielerzahl als Channel-Namen an
     und startet sie über das Kinetic Panel, wenn jemand in einen Steuer-Channel geht,
  5. bietet ein Dashboard mit Passwort: wer ist wo, Leute verschieben, Gruppen vergeben, Spieleserver starten,
  6. zählt die Online-Zeit aller und vergibt dafür Ränge (Servergruppen nur mit Abzeichen, z. B. „Legende · 1000 h“),
  7. legt jedem, der in den Knopf-Channel „➕ Eigener Channel“ geht, einen eigenen Raum an und löscht ihn, wenn er leer ist.

Die Einstellungen stehen in manage.json, die beim ersten Start angelegt wird. Was sich der Bot merkt (Online-Zeiten,
eigene Räume), steht in daten.json.
Es werden nur Module aus der Python-Standardbibliothek benutzt, pip ist nicht nötig.
"""
from hambot.starten import main

if __name__ == "__main__":
    main()
