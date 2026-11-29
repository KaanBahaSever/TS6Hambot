"""
Seite /bausteine (nur Admin, nicht im Menü): alle Bausteine der Seiten mit ihren Regeln, als lebendes Nachschlagewerk.
Neue Seiten nehmen nur diese Teile, dann passt alles zusammen.
"""

from .aussehen import li


def reihe(name, regel, ctrl):
    return (f"<div class='reihe bs-zeile'><div class=txt><b>{name}</b><small>{regel}</small></div>"
            f"<div class=ctrl>{ctrl}</div></div>")


def teil(titel, inhalt):
    return f"<section class='panel flach'><div class=ph><h2>{titel}</h2></div><div class=reihen>{inhalt}</div></section>"


def auswahl(name, klasse, beschriftung):
    optionen = "".join(f"<option>{t}</option>" for t in ("Lobby", "Ein sehr langer Channel-Name zum Ausprobieren", "AFK"))
    return f"<select class='dd {klasse}' name={name} aria-label='{beschriftung}'>{optionen}</select>"


class BausteineSeiten:
    def bausteine_seite(self, daten):
        knoepfe = teil("Knöpfe",
                       reihe("Primär", "Höhe 36 px, innen 16 px. Höchstens einer pro Bereich, für den nächsten Schritt.",
                             f"<button class='btn primary'>Speichern</button><button class='btn primary'>Weiter{li('rechts')}</button>")
                       + reihe("Normal", "Für alles andere. Icon 16 px mit 8 px Abstand, links oder rechts.",
                               f"<button class=btn>{li('plus')}Rang</button><button class=btn>Ändern</button>")
                       + reihe("Leise", "Zurück, Abbrechen, Verwerfen. Ohne Rahmen.", "<button class='btn leise'>Abbrechen</button>")
                       + reihe("Gefahr", "Rot, beim Darüberfahren leicht roter Grund. Löschen fragt vorher.",
                               "<button class='btn leise gefahr'>Entfernen</button><button class='btn gefahr'>Löschen</button>")
                       + reihe("Nur Icon", "36 × 36 px, immer mit Beschriftung für Screenreader. ⋮ öffnet ein Menü.",
                               f"<button class='ibtn ohne' aria-label=Mehr>{li('punkte')}</button>"
                               f"<button class=ibtn aria-label=Schließen>{li('x')}</button>")
                       + reihe("Gesperrt", "Halbe Deckkraft. Daneben steht, warum.",
                               f"<button class='btn primary' disabled>Weiter{li('rechts')}</button>"))
        wahl = teil("Auswahl",
                    reihe("Dropdown S · M · L", ("Feste Breite 140, 200 (Standard) oder 280 px. Wächst nie mit, lange "
                          "Einträge enden mit …"), auswahl("a", "s", "Größe S") + auswahl("b", "", "Größe M")
                          + auswahl("c", "l", "Größe L"))
                    + reihe("Dropdown im Formular", "Volle Breite der Spalte, höchstens 320 px.",
                            f"<div class='u-w260'>{auswahl('d', 'voll', 'Im Formular')}</div>")
                    + reihe("Segmente", "2 bis 6 kurze Möglichkeiten, die man auf einen Blick sehen soll.",
                            "<div class=seg><a href='#' aria-current=page>Einzeln</a><a href='#'>Alle</a></div>")
                    + reihe("Schalter", "An oder aus. Steht immer rechts in der Reihe.",
                            "<label class=schalter><input type=checkbox checked aria-label=Beispiel><span class=spur></span></label>")
                    + reihe("Chips als Leiter", "Gruppen nach Rangfolge. Grün heißt gewählt, ohne Haken, die Breite bleibt.",
                            f"<div class=lchips data-leiter=hoch><span class='lchip an fest'>{li('schloss')}Admin</span>"
                            "<label class=lchip><input type=checkbox name=l value=m checked>Member</label>"
                            "<label class=lchip><input type=checkbox name=l value=g>Guest</label></div>")
                    + reihe("Stepper", "Kleine Zahlen, nur die Zahl. Leer heißt ∞ (ohne Grenze).",
                            "<span class=stepper><button type=button data-schritt=-1 aria-label=Weniger>−</button>"
                            "<input type=text inputmode=numeric value=4 aria-label=Zahl placeholder=∞>"
                            "<button type=button data-schritt=1 aria-label=Mehr>+</button></span>"))
        hinweise = teil("Hinweise und Status",
                        reihe("Satz in Klartext", "Oben auf einer Seite: was gerade gilt, in einem Satz.",
                              f"<div class='satz u-mw420'>{li('info')}<p>Nur <b>Admin und Member</b> dürfen "
                              f"rein, alle dürfen reden.</p></div>")
                        + reihe("Hinweis-Kasten", "Sagt immer, was als Nächstes zu tun ist.",
                                "<p class='warn-box u-m0 u-mw360'>Warnung mit nächstem Schritt.</p>")
                        + reihe("Pille und Punkt", "Kurzer Zustand neben einem Namen.",
                                "<span class=pill>später</span><span class='pill ok'>an</span><span class='pill warn'>fehlt</span>"
                                "<span class='state good'><span class=dot></span>im TeamSpeak</span>"))
        laden = teil("Laden",
                     reihe("Skeleton", "Form wie der echte Inhalt, feste Beschriftungen bleiben echt.",
                           "<div class='u-w260 u-flex u-gap10 u-ai-center'><span class='sk schild'></span>"
                           "<div class='u-flex1 u-flex u-spalte u-gap7'><span class='sk bw-70'>"
                           "</span><span class='sk bw-40 hpx-8'></span></div></div>")
                     + reihe("Fortschritt", "Bei allem über 3 Sekunden: was passiert und wie weit.",
                             "<div class='prog u-w260'><i class='bw-40'></i></div>"))
        formular = (f"<form data-entwurf method=get action='/bausteine' class=stapel>{knoepfe}{wahl}{hinweise}{laden}</form>")
        return ("<p class=hint>Jede Seite baut nur aus diesen Teilen. Ändert man hier etwas, erscheint unten die "
                "Speichern-Leiste: Sie zählt geänderte Felder, nicht Klicks.</p>" + formular)
