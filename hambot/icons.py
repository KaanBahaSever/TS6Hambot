"""
Your own icons (PNG) from the folder hambot/icons. They are deliberately not in the repo: everyone puts their own there
(which names, see hambot/icons/README.md). If a picture is missing, the website shows none at that spot.
"""

import os


# In Docker in the data folder, otherwise as before in hambot/icons.
FOLDER = (os.path.join(os.environ["HAMBOT_DATA"], "icons") if os.environ.get("HAMBOT_DATA")
          else os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons"))


# File names from before 1.0.1 still work, as long as there is no file with the new name
OLD_NAMES = {"uebersicht": "overview", "spieleserver": "game_servers", "musikbot": "music_bot", "gruppen": "groups",
             "statistik": "statistics", "aktivitaet": "activity", "einstellungen": "settings", "konten": "accounts",
             "konto": "account", **{f"rang{i}": f"rank{i}" for i in range(1, 10)}}


def load_icons():
    icons = {}
    if not os.path.isdir(FOLDER):
        return icons
    for file in sorted(os.listdir(FOLDER)):
        if file.endswith(".png"):
            with open(os.path.join(FOLDER, file), "rb") as f:
                icons[file[:-4]] = f.read()
    for old, new in OLD_NAMES.items():
        if old in icons and new not in icons:
            icons[new] = icons[old]
    return icons


# Name -> content of the PNG file
ICONS = load_icons()
