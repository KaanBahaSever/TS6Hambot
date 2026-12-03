"""
Page /components (admin only, not in the menu): all building blocks of the pages with their rules, as a living
reference. New pages only use these parts, then everything fits together.
"""

from .layout import li


def entry(name, rule, ctrl):
    return (f"<div class='entry bs-line'><div class=txt><b>{name}</b><small>{rule}</small></div>"
            f"<div class=ctrl>{ctrl}</div></div>")


def part(title, content):
    return f"<section class='panel flat'><div class=ph><h2>{title}</h2></div><div class=entries>{content}</div></section>"


def selection(name, css_class, label):
    options = "".join(f"<option>{t}</option>" for t in ("Lobby", "Ein sehr langer Channel-Name zum Ausprobieren", "AFK"))
    return f"<select class='dd {css_class}' name={name} aria-label='{label}'>{options}</select>"


class ComponentsPages:
    def components_page(self, data):
        buttons = part("Knöpfe",
                       entry("Primär", "Höhe 36 px, innen 16 px. Höchstens einer pro Bereich, für den nächsten Schritt.",
                             f"<button class='btn primary'>Speichern</button><button class='btn primary'>Weiter{li('right')}</button>")
                       + entry("Normal", "Für alles andere. Icon 16 px mit 8 px Abstand, links oder rechts.",
                               f"<button class=btn>{li('plus')}Rang</button><button class=btn>Ändern</button>")
                       + entry("Leise", "Zurück, Abbrechen, Verwerfen. Ohne Rahmen.", "<button class='btn quiet'>Abbrechen</button>")
                       + entry("Gefahr", "Rot, beim Darüberfahren leicht roter Grund. Löschen fragt vorher.",
                               "<button class='btn quiet danger'>Entfernen</button><button class='btn danger'>Löschen</button>")
                       + entry("Nur Icon", "36 × 36 px, immer mit Beschriftung für Screenreader. ⋮ öffnet ein Menü.",
                               f"<button class='ibtn without' aria-label=Mehr>{li('dots')}</button>"
                               f"<button class=ibtn aria-label=Schließen>{li('x')}</button>")
                       + entry("Gesperrt", "Halbe Deckkraft. Daneben steht, warum.",
                               f"<button class='btn primary' disabled>Weiter{li('right')}</button>"))
        choice = part("Auswahl",
                    entry("Dropdown S · M · L", ("Feste Breite 140, 200 (Standard) oder 280 px. Wächst nie mit, lange "
                          "Einträge enden mit …"), selection("a", "s", "Größe S") + selection("b", "", "Größe M")
                          + selection("c", "l", "Größe L"))
                    + entry("Dropdown im Formular", "Volle Breite der Spalte, höchstens 320 px.",
                            f"<div class='u-w260'>{selection('d', 'full', 'Im Formular')}</div>")
                    + entry("Segmente", "2 bis 6 kurze Möglichkeiten, die man auf einen Blick sehen soll.",
                            "<div class=seg><a href='#' aria-current=page>Einzeln</a><a href='#'>Alle</a></div>")
                    + entry("Schalter", "An oder aus. Steht immer rechts in der Reihe.",
                            "<label class=toggle_switch><input type=checkbox checked aria-label=Beispiel><span class=track></span></label>")
                    + entry("Chips als Leiter", "Gruppen nach Rangfolge. Grün heißt gewählt, ohne Haken, die Breite bleibt.",
                            f"<div class=lchips data-ladder=up><span class='lchip on fixed'>{li('lock')}Admin</span>"
                            "<label class=lchip><input type=checkbox name=l value=m checked>Member</label>"
                            "<label class=lchip><input type=checkbox name=l value=g>Guest</label></div>")
                    + entry("Stepper", "Kleine Zahlen, nur die Zahl. Leer heißt ∞ (ohne Grenze).",
                            "<span class=stepper><button type=button data-step=-1 aria-label=Weniger>−</button>"
                            "<input type=text inputmode=numeric value=4 aria-label=Zahl placeholder=∞>"
                            "<button type=button data-step=1 aria-label=Mehr>+</button></span>"))
        hints = part("Hinweise und Status",
                        entry("Satz in Klartext", "Oben auf einer Seite: was gerade gilt, in einem Satz.",
                              f"<div class='sentence u-mw420'>{li('info')}<p>Nur <b>Admin und Member</b> dürfen "
                              f"rein, alle dürfen reden.</p></div>")
                        + entry("Hinweis-Kasten", "Sagt immer, was als Nächstes zu tun ist.",
                                "<p class='warn-box u-m0 u-mw360'>Warnung mit nächstem Schritt.</p>")
                        + entry("Pille und Punkt", "Kurzer Zustand neben einem Namen.",
                                "<span class=pill>später</span><span class='pill ok'>an</span><span class='pill warn'>fehlt</span>"
                                "<span class='state good'><span class=dot></span>im TeamSpeak</span>"))
        load = part("Laden",
                     entry("Skeleton", "Form wie der echte Inhalt, feste Beschriftungen bleiben echt.",
                           "<div class='u-w260 u-flex u-gap10 u-ai-center'><span class='sk plate'></span>"
                           "<div class='u-flex1 u-flex u-column u-gap7'><span class='sk bw-70'>"
                           "</span><span class='sk bw-40 hpx-8'></span></div></div>")
                     + entry("Fortschritt", "Bei allem über 3 Sekunden: was passiert und wie weit.",
                             "<div class='prog u-w260'><i class='bw-40'></i></div>"))
        form = (f"<form data-draft method=get action='/components' class=stack>{buttons}{choice}{hints}{load}</form>")
        return ("<p class=hint>Jede Seite baut nur aus diesen Teilen. Ändert man hier etwas, erscheint unten die "
                "Speichern-Leiste: Sie zählt geänderte Felder, nicht Klicks.</p>" + form)
