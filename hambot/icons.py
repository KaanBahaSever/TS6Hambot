"""
Eure eigenen Icons (PNG) aus dem Ordner hambot/icons. Sie sind absichtlich nicht im Repo: Jeder legt seine eigenen
dorthin (welche Namen, steht in hambot/icons/LIESMICH.md). Fehlt ein Bild, zeigt die Webseite an der Stelle keins.
"""

import os


# In Docker im Datenordner, sonst wie bisher in hambot/icons.
ORDNER = (os.path.join(os.environ["HAMBOT_DATEN"], "icons") if os.environ.get("HAMBOT_DATEN")
          else os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons"))


def icons_laden():
    icons = {}
    if not os.path.isdir(ORDNER):
        return icons
    for datei in sorted(os.listdir(ORDNER)):
        if datei.endswith(".png"):
            with open(os.path.join(ORDNER, datei), "rb") as f:
                icons[datei[:-4]] = f.read()
    return icons


# Name -> Inhalt der PNG-Datei
ICONS = icons_laden()
