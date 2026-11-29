"""Rechte der Servergruppen und Channels: Schalter, Stufen und Leitern (Power gegen benötigte Power)."""

from .sprache import merken


# Gruppen mit diesem Schutz (i_group_needed_member_add_power/remove_power) kann niemand von Hand vergeben, auch kein
# Server Admin (75). Das macht nur der Bot, dessen Web Query volle Power hat, und die Webseite über ihn.
SCHUTZ_NUR_BOT = 100
# So viel „Rauswerf-Power“ bekommt der Besitzer eines eigenen Raums. Wer mehr braucht, um rausgeworfen zu werden
# (i_client_needed_kick_from_channel_power, bei Admins normalerweise 50 oder mehr), bleibt drin.
RAUM_WERFEN_POWER = 25
RAUM_BEREICH = "Eigene Räume"        # Name des Bereichs, falls die Räume einen eigenen bekommen
BESITZER_GRUPPE = "Raum-Besitzer"    # Channelgruppe für den Besitzer eines eigenen Raums

# Was der Besitzer in seinem Raum darf (Häkchen unter Bot → Funktionen → Eigene Räume) und welche TS-Rechte dazugehören.
# Gleiche Rechte in zwei Einträgen haben denselben Wert.
BESITZER_RECHTE = [
    ("umbenennen", merken("Raum umbenennen, Thema und Beschreibung ändern"),
     {"b_channel_modify_name": 1, "b_channel_modify_topic": 1, "b_channel_modify_description": 1, "i_channel_modify_power": 25}),
    ("passwort", merken("Passwort setzen"), {"b_channel_modify_password": 1, "i_channel_modify_power": 25}),
    ("plaetze", merken("Höchstzahl an Leuten festlegen"), {"b_channel_modify_maxclients": 1, "i_channel_modify_power": 25}),
    ("rauswerfen", merken("Leute aus dem Raum werfen (keine Admins)"), {"i_client_kick_from_channel_power": RAUM_WERFEN_POWER}),
]

# Rechte wie bei Discord (Seite Gruppen). Schalter: Schlüssel, Text, Bereich und die TS-Rechte, die beim Einschalten
# gesetzt werden. Ob ein Schalter an ist, entscheidet sein erstes Recht (mindestens dieser Wert). Ausschalten nimmt
# seine Rechte wieder heraus, außer ein anderer eingeschalteter Schalter braucht sie auch. Steht beim Wert WIE_GUEST
# dabei, setzt Ausschalten den Wert von Guest, denn ohne das Recht ginge gar nichts mehr (z. B. niemanden sehen).
WIE_GUEST = "wie Guest"
SERVER_SCHALTER = [
    ("anstupsen", merken("Andere anstupsen und privat anschreiben"), "leute",
     {"i_client_poke_power": 25, "i_client_private_textmessage_power": 25}),
    ("prio", merken("Prioritätssprecher: Wenn er spricht, werden alle anderen leiser"), "leute",
     {"b_client_is_priority_speaker": 1}),
    ("ip_sehen", merken("Sieht die IP-Adressen anderer Leute (in den Verbindungsinfos)"), "leute",
     {"b_client_remoteaddress_view": 1}),
    ("channel_kurz", merken("Vorübergehende Channels anlegen (verschwinden, wenn sie leer sind)"), "channels",
     {"b_channel_create_temporary": 1, "b_channel_create_child": 1}),
    ("channel_fest", merken("Dauerhafte Channels anlegen"), "channels",
     {"b_channel_create_permanent": 1, "b_channel_create_semi_permanent": 1, "b_channel_create_child": 1}),
    ("bearbeiten", merken("Fremde Channels bearbeiten (Name, Thema, Passwort, Plätze, Reihenfolge)"), "channels",
     {"b_channel_modify_name": 1, "i_channel_modify_power": 75, "b_channel_modify_topic": 1,
      "b_channel_modify_description": 1, "b_channel_modify_password": 1, "b_channel_modify_maxclients": 1,
      "b_channel_modify_sortorder": 1, "b_channel_modify_parent": 1}),
    ("loeschen", merken("Channels löschen"), "channels",
     {"b_channel_delete_permanent": 1, "i_channel_delete_power": 75, "b_channel_delete_semi_permanent": 1,
      "b_channel_delete_temporary": 1, "b_channel_delete_flag_force": 1}),
    ("alle_sehen", merken("Sieht alle Channels und wer drin ist (abonniert jeden Channel)"), "channels",
     {"i_channel_subscribe_power": (100, WIE_GUEST), "i_channel_description_view_power": (100, WIE_GUEST)}),
    ("ueberall_rein", merken("Kommt in jeden Channel, auch mit Passwort oder wenn er voll ist"), "channels",
     {"b_channel_join_ignore_password": 1, "b_channel_join_ignore_maxclients": 1, "i_channel_join_power": (75, WIE_GUEST)}),
    # Wer wo hochladen darf, steht bei den Channel-Rechten (Seite Channels), siehe CHANNEL_LEITERN.
]
# Wie viel jemand hochladen darf, pro Servergruppe in MB. Leer heißt unbegrenzt (-1).
DATEI_GRENZEN = [("i_ft_max_file_size_mb", merken("Größte Datei")), ("i_ft_quota_mb_upload_per_client", merken("Insgesamt hochladen"))]
# Channelgruppen bekommen dieselben Schalter wie der Raum-Besitzer. Rauswerfen steht bei den Häkchen darunter.
CHANNEL_TEXTE = {"umbenennen": merken("Channel umbenennen, Thema und Beschreibung ändern")}
CHANNEL_SCHALTER = [(k, CHANNEL_TEXTE.get(k, text), "channel", rechte) for k, text, rechte in BESITZER_RECHTE
                    if k != "rauswerfen"]
# Wer wen verschieben, rauswerfen oder bannen darf: Bei jeder Gruppe sind die Gruppen angekreuzt, die sie trifft.
# TeamSpeak kennt dafür nur Zahlen (A trifft B, wenn A-Power >= benötigte Power von B), die rechnet der Bot aus.
# Schlüssel, Text, Verb für Meldungen, Power, benötigte Power, Rechte, die dazugehören, solange die Gruppe jemanden trifft.
ZIEL_RECHTE = [
    ("verschieben", merken("Leute verschieben"), merken("verschieben"), "i_client_move_power", "i_client_needed_move_power", {}),
    ("werfen_channel", merken("Aus dem Channel werfen"), merken("aus dem Channel werfen"), "i_client_kick_from_channel_power",
     "i_client_needed_kick_from_channel_power", {}),
    ("werfen_server", merken("Vom Server werfen"), merken("vom Server werfen"), "i_client_kick_from_server_power",
     "i_client_needed_kick_from_server_power", {}),
    ("bannen", merken("Bannen"), merken("bannen"), "i_client_ban_power", "i_client_needed_ban_power",
     {"b_client_ban_create": 1, "b_client_ban_list": 1}),
]
VERGEBEN_RECHTE = ("i_group_needed_member_add_power", "i_group_needed_member_remove_power")

# Channel-Rechte (Seite Channels): Wer in welchen Channel darf und wo hochgeladen werden darf. Auch hier vergleicht
# TeamSpeak nur Zahlen, Power der Gruppe gegen benötigte Power des Channels. Die Häkchen aller Channels rechnet der Bot
# wie oben in Stufen um. Schlüssel, Text, Power, benötigte Power, höchste Stufe beim Umrechnen. Beim Reinkommen bleiben
# die Stufen bis 75, so kommt eine Gruppe mit dem Schalter „Kommt in jeden Channel“ (75) wirklich überall rein.
CHANNEL_LEITERN = [
    ("rein", merken("Wer darf rein"), "i_channel_join_power", "i_channel_needed_join_power", 75),
    ("hochladen", merken("Wer darf hochladen"), "i_ft_file_upload_power", "i_ft_needed_file_upload_power", 100),
]
# Vorlagen zum Ausfüllen der Häkchen eines Channels: "alle", "ohne_gast" (alle außer Guest und den Rängen) oder "keine"
# (nur wer immer darf). stumm: niemand darf reden.
KANAL_VORLAGEN = [
    (merken("Offen"), {"rein": "alle", "hochladen": "keine"}),
    (merken("Ohne Gäste"), {"rein": "ohne_gast", "hochladen": "keine"}),
    (merken("Nur Admins"), {"rein": "keine", "hochladen": "keine"}),
    ("Upload-Channel", {"rein": "alle", "hochladen": "alle"}),
    ("AFK", {"rein": "alle", "hochladen": "keine", "stumm": True}),
]
# Gruppen mit so viel Power dürfen immer, ihre Häkchen sind fest (Admins). Ein Channel, der so viel braucht, ist nur für sie.
IMMER = 100
# Benötigte Sprech-Power in Channels, in denen niemand reden soll (z. B. AFK).
STUMM = 100
# Spacer (Trennlinien im Channel-Baum), Vorlage „Gesperrt“: Für fast alles braucht man dort mehr Power, als jede Gruppe
# hat, auch Admins (100). Wer nicht rein darf, kann auch niemanden hineinschieben. Umbenennen und verschieben dürfen
# Gruppen mit dem Schalter „Fremde Channels bearbeiten“ (75) weiter, also die Admins. Recht, was es sperrt, Wert.
SPACER_SPERRE = 1000
SPACER_RECHTE = [
    ("i_channel_needed_join_power", merken("reingehen und hineinschieben"), SPACER_SPERRE),
    ("i_channel_needed_modify_power", merken("bearbeiten und verschieben (außer Admins)"), 75),
    ("i_channel_needed_delete_power", merken("löschen"), SPACER_SPERRE),
    ("i_ft_needed_file_upload_power", merken("hochladen"), SPACER_SPERRE),
    ("i_ft_needed_file_browse_power", merken("Dateien ansehen"), SPACER_SPERRE),
]


def ist_trenner(name):
    """Gruppen ohne Buchstaben und Ziffern im Namen (z. B. „━━━━━“) trennen im TS-Programm nur die Gruppenliste."""
    return not any(z.isalnum() for z in str(name))


def guest_fehlt(guest, gruppe):
    """
    Die Rechte, die Guest hat und eine andere Gruppe nicht. Ohne die Rechte, die zur Gruppe selbst gehören (Icon,
    Sortierung, wer sie vergeben darf) und ohne die, die die Seite aus den Häkchen „wen verschieben, rauswerfen,
    bannen“ ausrechnet. Die übernimmt „Fehlende Guest-Rechte übernehmen“ nicht.
    """
    eigene = {"i_icon_id", "b_group_is_permanent"} | {p for _, _, _, power, needed, _ in ZIEL_RECHTE for p in (power, needed)}
    return sorted(p for p, w in guest["rechte"].items() if p not in gruppe["rechte"] and p not in eigene
                  and not p.startswith("i_group_") and w.get("permnegated") != "1")


def recht_wert(gruppe, perm):
    """Wert eines Rechts einer ausgelesenen Gruppe als Zahl. 0, wenn die Gruppe es nicht setzt oder verneint."""
    p = gruppe["rechte"].get(perm)
    if not p or p.get("permnegated") == "1":
        return 0
    try:
        return int(p.get("permvalue") or 0)
    except ValueError:
        return 0


def an_wert(wert):
    """Der Wert eines Schalter-Rechts beim Einschalten (bei (Wert, WIE_GUEST) der erste Teil)."""
    return wert[0] if isinstance(wert, tuple) else wert


def schalter_an(gruppe, rechte):
    """Ein Schalter gilt als an, wenn die Gruppe sein erstes Recht mindestens mit seinem Wert hat."""
    perm, wert = next(iter(rechte.items()))
    return recht_wert(gruppe, perm) >= an_wert(wert)


class Unpassend(Exception):
    """Die Häkchen lassen sich nicht in TeamSpeak-Zahlen umrechnen. args: (Gruppe a, Gruppe b, Ziel nur bei a, Ziel nur bei b)."""


def stufen_rechnen(ziele, wer, hoechstens=100):
    """
    Rechnet aus, wer wen treffen darf (wer: Gruppe -> Menge der Ziel-Gruppen), in TeamSpeak-Zahlen um.
    TeamSpeak vergleicht nur Power mit benötigter Power, deshalb müssen die Mengen ineinander passen: Wer mehr Gruppen
    trifft, trifft auch alle, die ein anderer trifft. Gibt (Power je Gruppe, benötigte Power je Ziel) zurück.
    Ziele, die niemand trifft, bekommen die höchste Stufe (höchstens 100, das schafft die Web Query des Bots noch).
    """
    mengen = sorted({frozenset(m) for m in wer.values() if m}, key=len)
    for a, b in zip(mengen, mengen[1:]):
        if not a <= b:
            name = {m: k for k, m in ((k, frozenset(m)) for k, m in wer.items())}
            raise Unpassend(name[a], name[b], sorted(a - b)[0], sorted(b - a)[0] if b - a else None)
    schritt = min(10, hoechstens // (len(mengen) + 1))
    needed = {z: schritt * next((i + 1 for i, m in enumerate(mengen) if z in m), len(mengen) + 1) for z in ziele}
    power = {k: schritt * (mengen.index(frozenset(m)) + 1) if m else 0 for k, m in wer.items()}
    return power, needed


def leiter_rechnen(wer, ziele, power_ist, needed_ist, hoechstens):
    """
    Wie stufen_rechnen, für die Channel-Rechte: wer = Gruppe -> Menge der Channels, in die sie darf. Hier reicht
    Power >= benötigte Power (auch 0 >= 0), ein Channel, in den alle dürfen, braucht also gar nichts. Vorhandene Zahlen
    bleiben, wo sie schon passen, damit möglichst wenig geändert wird. Gibt (Power je Gruppe, benötigte Power je Channel).
    """
    darf = {z: {g for g, m in wer.items() if z in m} for z in ziele}

    def passt(power, needed):
        return all({g for g in wer if power[g] >= needed[z]} == darf[z] for z in ziele)

    if passt(power_ist, needed_ist):
        return dict(power_ist), dict(needed_ist)
    neu_p, neu_n = stufen_rechnen(ziele, wer, hoechstens)
    for z in ziele:
        if darf[z] == set(wer):
            neu_n[z] = 0
    # Alte Zahlen zurücknehmen, wo sie zu den neuen passen: einmal erst bei den Gruppen, einmal erst bei den Channels.
    # Dazu, wenn es geht, nur die Gruppen ändern oder nur die Channels. Davon das, was am wenigsten ändert.
    loesungen = []
    power = {}
    for g, m in wer.items():
        drin = max((needed_ist[z] for z in m), default=0)
        if {z for z in ziele if power_ist[g] >= needed_ist[z]} == m:
            power[g] = power_ist[g]
        elif drin < min((needed_ist[z] for z in ziele if z not in m), default=drin + 1):
            power[g] = drin
    needed = {}
    for z in ziele:
        raus = [power_ist[g] for g in wer if g not in darf[z]]
        n = max(raus) + 1 if raus else 0
        if {g for g in wer if power_ist[g] >= needed_ist[z]} == darf[z]:
            needed[z] = needed_ist[z]
        elif n <= min((power_ist[g] for g in darf[z]), default=n) and n <= hoechstens:
            needed[z] = n
    for p, n in ((power, needed_ist), (power_ist, needed)):
        if len(p) == len(wer) and len(n) == len(ziele) and passt(p, n):
            loesungen.append((sum(p[g] != power_ist[g] for g in wer) + sum(n[z] != needed_ist[z] for z in ziele),
                              dict(p), dict(n)))
    for gruppen_zuerst in (True, False):
        power, needed = dict(neu_p), dict(neu_n)
        for teil in ("gruppen", "channels") if gruppen_zuerst else ("channels", "gruppen"):
            if teil == "gruppen":
                for g, m in wer.items():
                    if {z for z in ziele if power_ist[g] >= needed[z]} == m:
                        power[g] = power_ist[g]
            else:
                for z in ziele:
                    if {g for g in wer if power[g] >= needed_ist[z]} == darf[z]:
                        needed[z] = needed_ist[z]
        if passt(power, needed):
            loesungen.append((sum(power[g] != power_ist[g] for g in wer) + sum(needed[z] != needed_ist[z] for z in ziele),
                              power, needed))
    _, power, needed = min(loesungen, key=lambda x: x[0])
    return power, needed


# ---------------------------------------------------------------------------------------------
# Rangfolge: Die Servergruppen stehen in Stufen (oben stark, unten Guest). Daraus rechnet der Bot alle Zahlen: Reinkommen
# und Hochladen gelten für eine Stufe und alles darüber, Verschieben, Werfen und Bannen nur für tiefere Stufen.
# Gruppen, die überall hindürfen (Reinkommen ab 75), stehen fest oben und bleiben, wie sie sind.
# ---------------------------------------------------------------------------------------------

OBEN_FEST = 75          # ab dieser Reinkommen-Power steht eine Gruppe fest ganz oben (Admins, „Kommt in jeden Channel“)
STUFEN_HOECHSTENS = 70  # höchster Wert, den eine Stufe bekommt; darüber liegen nur die festen Gruppen


def stufen_werte(anzahl):
    """Werte der Stufen von oben nach unten, die unterste bekommt 0. Höchstens STUFEN_HOECHSTENS, immer verschieden."""
    if anzahl <= 1:
        return [0] * anzahl
    schritt = max(1, min(10, STUFEN_HOECHSTENS // (anzahl - 1)))
    return [schritt * (anzahl - 1 - i) for i in range(anzahl)]


def rangfolge_rechnen(stufen, gruppen, kanaele, fest, raum=None):
    """
    stufen: Liste von Listen mit Gruppen-Schlüsseln, oben zuerst (ohne die festen Gruppen). gruppen: Schlüssel -> Gruppe
    (ausgelesen, mit "rechte"), auch Channelgruppen. kanaele: ausgelesene Channels. fest: Schlüssel der festen Gruppen.
    Gibt {Schlüssel: {Recht: Wert oder None}} zurück. Was ein Channel oder eine Gruppe bisher erlaubte bzw. traf,
    bleibt so nah wie möglich: Ein Channel gilt ab der untersten Stufe, die bisher hinein durfte (wer jetzt darüber steht,
    darf mit). Eine Gruppe trifft ab der obersten Stufe unter ihr, die sie bisher treffen konnte.
    """
    werte = stufen_werte(len(stufen))
    stufe_von = {k: i for i, st in enumerate(stufen) for k in st}
    soll = {}

    def setzen(k, perm, w):
        soll.setdefault(k, {})[perm] = w if w else None

    def wert(g, perm):
        return recht_wert(g, perm)

    # Reinkommen und Hochladen
    for _, _, power, needed, _ in CHANNEL_LEITERN:
        for k, i in stufe_von.items():
            setzen(k, power, werte[i])
        for kanal in kanaele:
            if kanal.get("standard") and power == "i_channel_join_power":
                setzen(kanal["key"], needed, 0)
                continue
            darf = [stufe_von[k] for k in stufe_von if wert(gruppen[k], power) >= wert(kanal, needed)]
            if darf:
                setzen(kanal["key"], needed, werte[max(darf)])
            else:
                # Bisher nur die festen Gruppen: bleibt so, aber sicher über allen Stufen
                setzen(kanal["key"], needed, max(wert(kanal, needed), (werte[0] if werte else 0) + 1))

    # Verschieben, Rauswerfen, Bannen
    for _, _, _, power, needed, _ in ZIEL_RECHTE:
        for k, i in stufe_von.items():
            setzen(k, needed, werte[i])
        for k in fest:
            if wert(gruppen[k], needed) < OBEN_FEST:
                setzen(k, needed, OBEN_FEST)   # feste Gruppen trifft keine Stufe
        for k, g in gruppen.items():
            if k in fest or g.get("geschuetzt"):
                continue
            p = wert(g, power)
            if g["art"] == "Server" and k not in stufe_von:
                continue
            eigene = stufe_von.get(k, -1)
            traf = [stufe_von[z] for z in stufe_von if p > 0 and p >= wert(gruppen[z], needed) and stufe_von[z] > eigene]
            if g["art"] == "Channel" and not p:
                continue
            setzen(k, power, max(werte[min(traf)], 1) if traf else 0)
    # Der Besitzer eines eigenen Raums (Channelgruppe) wirft alle, die selbst niemanden aus Channels werfen dürfen:
    # die unteren Stufen, in denen keine Gruppe Rauswerf-Power hat.
    if raum and raum in gruppen:
        power = "i_client_kick_from_channel_power"
        def kick(k):
            return (soll[k][power] or 0) if power in soll.get(k, {}) else wert(gruppen[k], power)

        ohne = [i for i in range(len(stufen)) if not any(kick(k) for k in stufen[i])]
        unten = len(stufen)
        while unten - 1 in ohne:
            unten -= 1
        setzen(raum, power, max(werte[unten], 1) if unten < len(stufen) else 0)
    return soll


def rangfolge_pruefen(stufen, soll, gruppen, kanaele, fest):
    """
    Prüft ein Ergebnis von rangfolge_rechnen und gibt eine Liste von Fehlern zurück (leer = alles gut):
    Werte fallen von oben nach unten, keine Stufe trifft die eigene oder eine höhere oder eine feste Gruppe, und jeder
    Channel lässt genau eine Stufe und alles darüber hinein.
    """
    fehler = []

    def w(k, perm):
        if k in soll and perm in soll[k]:
            return soll[k][perm] or 0
        return recht_wert(gruppen.get(k) or next(x for x in kanaele if x["key"] == k), perm)

    stufe_von = {k: i for i, st in enumerate(stufen) for k in st}
    for _, _, power, needed, _ in CHANNEL_LEITERN:
        for kanal in kanaele:
            rein = sorted(stufe_von[k] for k in stufe_von if w(k, power) >= w(kanal["key"], needed))
            if rein and set(rein) != set(range(max(rein) + 1)):
                fehler.append(f"{kanal['name']}: keine Leiter bei {power}")
    for _, _, _, power, needed, _ in ZIEL_RECHTE:
        for k, i in stufe_von.items():
            p = w(k, power)
            for z, j in stufe_von.items():
                if p > 0 and p >= w(z, needed) and j <= i:
                    fehler.append(f"{gruppen[k]['name']} trifft {gruppen[z]['name']} ({power}), steht aber nicht darunter")
            for z in fest:
                if p > 0 and p >= w(z, needed):
                    fehler.append(f"{gruppen[k]['name']} trifft die feste Gruppe {gruppen[z]['name']} ({power})")
    return fehler
