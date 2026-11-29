"""Rechte der Servergruppen und Channels: Schalter, Stufen und Leitern (Power gegen benötigte Power)."""

from .i18n import mark


# Gruppen mit diesem Schutz (i_group_needed_member_add_power/remove_power) kann niemand von Hand vergeben, auch kein
# Server Admin (75). Das macht nur der Bot, dessen Web Query volle Power hat, und die Webseite über ihn.
PROTECTION_ONLY_BOT = 100
# So viel „Rauswerf-Power“ bekommt der Besitzer eines eigenen Raums. Wer mehr braucht, um rausgeworfen zu werden
# (i_client_needed_kick_from_channel_power, bei Admins normalerweise 50 oder mehr), bleibt drin.
ROOM_KICK_POWER = 25
ROOM_AREA = "Eigene Räume"        # Name des Bereichs, falls die Räume einen eigenen bekommen
OWNER_GROUP = "Raum-Besitzer"    # Channelgruppe für den Besitzer eines eigenen Raums

# Was der Besitzer in seinem Raum darf (Häkchen unter Bot → Funktionen → Eigene Räume) und welche TS-Rechte dazugehören.
# Gleiche Rechte in zwei Einträgen haben denselben Wert.
OWNER_PERMISSIONS = [
    ("rename", mark("Rename the room, change topic and description"),
     {"b_channel_modify_name": 1, "b_channel_modify_topic": 1, "b_channel_modify_description": 1, "i_channel_modify_power": 25}),
    ("password", mark("Set a password"), {"b_channel_modify_password": 1, "i_channel_modify_power": 25}),
    ("places", mark("Set the max. number of people"), {"b_channel_modify_maxclients": 1, "i_channel_modify_power": 25}),
    ("kick", mark("Kick people from the room (not admins)"), {"i_client_kick_from_channel_power": ROOM_KICK_POWER}),
]

# Rechte wie bei Discord (Seite Gruppen). Schalter: Schlüssel, Text, Bereich und die TS-Rechte, die beim Einschalten
# gesetzt werden. Ob ein Schalter an ist, entscheidet sein erstes Recht (mindestens dieser Wert). Ausschalten nimmt
# seine Rechte wieder heraus, außer ein anderer eingeschalteter Schalter braucht sie auch. Steht beim Wert WIE_GUEST
# dabei, setzt Ausschalten den Wert von Guest, denn ohne das Recht ginge gar nichts mehr (z. B. niemanden sehen).
LIKE_GUEST = "wie Guest"
SERVER_SWITCH = [
    ("poke", mark("Poke others and send private messages"), "crowd",
     {"i_client_poke_power": 25, "i_client_private_textmessage_power": 25}),
    ("prio", mark("Priority speaker: when they talk, everyone else gets quieter"), "crowd",
     {"b_client_is_priority_speaker": 1}),
    ("see_ip", mark("Sees other people's IP addresses (in the connection info)"), "crowd",
     {"b_client_remoteaddress_view": 1}),
    ("channel_short", mark("Create temporary channels (they vanish when empty)"), "channels",
     {"b_channel_create_temporary": 1, "b_channel_create_child": 1}),
    ("channel_fixed", mark("Create permanent channels"), "channels",
     {"b_channel_create_permanent": 1, "b_channel_create_semi_permanent": 1, "b_channel_create_child": 1}),
    ("edit", mark("Edit other channels (name, topic, password, slots, order)"), "channels",
     {"b_channel_modify_name": 1, "i_channel_modify_power": 75, "b_channel_modify_topic": 1,
      "b_channel_modify_description": 1, "b_channel_modify_password": 1, "b_channel_modify_maxclients": 1,
      "b_channel_modify_sortorder": 1, "b_channel_modify_parent": 1}),
    ("delete", mark("Delete channels"), "channels",
     {"b_channel_delete_permanent": 1, "i_channel_delete_power": 75, "b_channel_delete_semi_permanent": 1,
      "b_channel_delete_temporary": 1, "b_channel_delete_flag_force": 1}),
    ("see_all", mark("Sees all channels and who is in them (subscribes to every channel)"), "channels",
     {"i_channel_subscribe_power": (100, LIKE_GUEST), "i_channel_description_view_power": (100, LIKE_GUEST)}),
    ("everywhere_join", mark("Gets into every channel, even with a password or when it is full"), "channels",
     {"b_channel_join_ignore_password": 1, "b_channel_join_ignore_maxclients": 1, "i_channel_join_power": (75, LIKE_GUEST)}),
    # Wer wo hochladen darf, steht bei den Channel-Rechten (Seite Channels), siehe CHANNEL_LEITERN.
]
# Wie viel jemand hochladen darf, pro Servergruppe in MB. Leer heißt unbegrenzt (-1).
FILE_LIMITS = [("i_ft_max_file_size_mb", mark("Largest file")), ("i_ft_quota_mb_upload_per_client", mark("Total upload"))]
# Channelgruppen bekommen dieselben Schalter wie der Raum-Besitzer. Rauswerfen steht bei den Häkchen darunter.
CHANNEL_TEXTS = {"rename": mark("Rename the channel, change topic and description")}
CHANNEL_SWITCH = [(k, CHANNEL_TEXTS.get(k, text), "channel", permissions) for k, text, permissions in OWNER_PERMISSIONS
                    if k != "kick"]
# Wer wen verschieben, rauswerfen oder bannen darf: Bei jeder Gruppe sind die Gruppen angekreuzt, die sie trifft.
# TeamSpeak kennt dafür nur Zahlen (A trifft B, wenn A-Power >= benötigte Power von B), die rechnet der Bot aus.
# Schlüssel, Text, Verb für Meldungen, Power, benötigte Power, Rechte, die dazugehören, solange die Gruppe jemanden trifft.
TARGET_PERMISSIONS = [
    ("move", mark("Move people"), mark("move"), "i_client_move_power", "i_client_needed_move_power", {}),
    ("kick_channel", mark("Kick from the channel"), mark("kick from the channel"), "i_client_kick_from_channel_power",
     "i_client_needed_kick_from_channel_power", {}),
    ("kick_server", mark("Kick from the server"), mark("kick from the server"), "i_client_kick_from_server_power",
     "i_client_needed_kick_from_server_power", {}),
    ("ban", mark("Ban"), mark("ban"), "i_client_ban_power", "i_client_needed_ban_power",
     {"b_client_ban_create": 1, "b_client_ban_list": 1}),
]
ASSIGN_PERMISSIONS = ("i_group_needed_member_add_power", "i_group_needed_member_remove_power")

# Channel-Rechte (Seite Channels): Wer in welchen Channel darf und wo hochgeladen werden darf. Auch hier vergleicht
# TeamSpeak nur Zahlen, Power der Gruppe gegen benötigte Power des Channels. Die Häkchen aller Channels rechnet der Bot
# wie oben in Stufen um. Schlüssel, Text, Power, benötigte Power, höchste Stufe beim Umrechnen. Beim Reinkommen bleiben
# die Stufen bis 75, so kommt eine Gruppe mit dem Schalter „Kommt in jeden Channel“ (75) wirklich überall rein.
CHANNEL_LADDERS = [
    ("join", mark("Who may join"), "i_channel_join_power", "i_channel_needed_join_power", 75),
    ("upload", mark("Who may upload"), "i_ft_file_upload_power", "i_ft_needed_file_upload_power", 100),
]
# Vorlagen zum Ausfüllen der Häkchen eines Channels: "alle", "ohne_gast" (alle außer Guest und den Rängen) oder "keine"
# (nur wer immer darf). stumm: niemand darf reden.
CHANNEL_TEMPLATES = [
    (mark("Public"), {"join": "everyone", "upload": "none"}),
    (mark("No guests"), {"join": "without_guest", "upload": "none"}),
    (mark("Admins only"), {"join": "none", "upload": "none"}),
    ("Upload-Channel", {"join": "everyone", "upload": "everyone"}),
    ("AFK", {"join": "everyone", "upload": "none", "silent": True}),
]
# Gruppen mit so viel Power dürfen immer, ihre Häkchen sind fest (Admins). Ein Channel, der so viel braucht, ist nur für sie.
ALWAYS = 100
# Benötigte Sprech-Power in Channels, in denen niemand reden soll (z. B. AFK).
MUTED = 100
# Spacer (Trennlinien im Channel-Baum), Vorlage „Gesperrt“: Für fast alles braucht man dort mehr Power, als jede Gruppe
# hat, auch Admins (100). Wer nicht rein darf, kann auch niemanden hineinschieben. Umbenennen und verschieben dürfen
# Gruppen mit dem Schalter „Fremde Channels bearbeiten“ (75) weiter, also die Admins. Recht, was es sperrt, Wert.
SPACER_LOCK = 1000
SPACER_PERMISSIONS = [
    ("i_channel_needed_join_power", mark("join and drag people in"), SPACER_LOCK),
    ("i_channel_needed_modify_power", mark("edit and move (except admins)"), 75),
    ("i_channel_needed_delete_power", mark("delete"), SPACER_LOCK),
    ("i_ft_needed_file_upload_power", mark("upload"), SPACER_LOCK),
    ("i_ft_needed_file_browse_power", mark("browse files"), SPACER_LOCK),
]


def is_separator(name):
    """Gruppen ohne Buchstaben und Ziffern im Namen (z. B. „━━━━━“) trennen im TS-Programm nur die Gruppenliste."""
    return not any(z.isalnum() for z in str(name))


def guest_missing(guest, group):
    """
    Die Rechte, die Guest hat und eine andere Gruppe nicht. Ohne die Rechte, die zur Gruppe selbst gehören (Icon,
    Sortierung, wer sie vergeben darf) und ohne die, die die Seite aus den Häkchen „wen verschieben, rauswerfen,
    bannen“ ausrechnet. Die übernimmt „Fehlende Guest-Rechte übernehmen“ nicht.
    """
    own = {"i_icon_id", "b_group_is_permanent"} | {p for _, _, _, power, needed, _ in TARGET_PERMISSIONS for p in (power, needed)}
    return sorted(p for p, w in guest["permissions"].items() if p not in group["permissions"] and p not in own
                  and not p.startswith("i_group_") and w.get("permnegated") != "1")


def permission_value(group, perm):
    """Wert eines Rechts einer ausgelesenen Gruppe als Zahl. 0, wenn die Gruppe es nicht setzt oder verneint."""
    p = group["permissions"].get(perm)
    if not p or p.get("permnegated") == "1":
        return 0
    try:
        return int(p.get("permvalue") or 0)
    except ValueError:
        return 0


def on_value(value):
    """Der Wert eines Schalter-Rechts beim Einschalten (bei (Wert, WIE_GUEST) der erste Teil)."""
    return value[0] if isinstance(value, tuple) else value


def switch_on(group, permissions):
    """Ein Schalter gilt als an, wenn die Gruppe sein erstes Recht mindestens mit seinem Wert hat."""
    perm, value = next(iter(permissions.items()))
    return permission_value(group, perm) >= on_value(value)


class Unsuitable(Exception):
    """Die Häkchen lassen sich nicht in TeamSpeak-Zahlen umrechnen. args: (Gruppe a, Gruppe b, Ziel nur bei a, Ziel nur bei b)."""


def compute_levels(targets, person, at_most=100):
    """
    Rechnet aus, wer wen treffen darf (wer: Gruppe -> Menge der Ziel-Gruppen), in TeamSpeak-Zahlen um.
    TeamSpeak vergleicht nur Power mit benötigter Power, deshalb müssen die Mengen ineinander passen: Wer mehr Gruppen
    trifft, trifft auch alle, die ein anderer trifft. Gibt (Power je Gruppe, benötigte Power je Ziel) zurück.
    Ziele, die niemand trifft, bekommen die höchste Stufe (höchstens 100, das schafft die Web Query des Bots noch).
    """
    amounts = sorted({frozenset(m) for m in person.values() if m}, key=len)
    for a, b in zip(amounts, amounts[1:]):
        if not a <= b:
            name = {m: k for k, m in ((k, frozenset(m)) for k, m in person.items())}
            raise Unsuitable(name[a], name[b], sorted(a - b)[0], sorted(b - a)[0] if b - a else None)
    step = min(10, at_most // (len(amounts) + 1))
    needed = {z: step * next((i + 1 for i, m in enumerate(amounts) if z in m), len(amounts) + 1) for z in targets}
    power = {k: step * (amounts.index(frozenset(m)) + 1) if m else 0 for k, m in person.items()}
    return power, needed


def compute_ladder(person, targets, power_is, needed_is, at_most):
    """
    Wie stufen_rechnen, für die Channel-Rechte: wer = Gruppe -> Menge der Channels, in die sie darf. Hier reicht
    Power >= benötigte Power (auch 0 >= 0), ein Channel, in den alle dürfen, braucht also gar nichts. Vorhandene Zahlen
    bleiben, wo sie schon passen, damit möglichst wenig geändert wird. Gibt (Power je Gruppe, benötigte Power je Channel).
    """
    may = {z: {g for g, m in person.items() if z in m} for z in targets}

    def fits(power, needed):
        return all({g for g in person if power[g] >= needed[z]} == may[z] for z in targets)

    if fits(power_is, needed_is):
        return dict(power_is), dict(needed_is)
    new_p, new_n = compute_levels(targets, person, at_most)
    for z in targets:
        if may[z] == set(person):
            new_n[z] = 0
    # Alte Zahlen zurücknehmen, wo sie zu den neuen passen: einmal erst bei den Gruppen, einmal erst bei den Channels.
    # Dazu, wenn es geht, nur die Gruppen ändern oder nur die Channels. Davon das, was am wenigsten ändert.
    solutions = []
    power = {}
    for g, m in person.items():
        inside = max((needed_is[z] for z in m), default=0)
        if {z for z in targets if power_is[g] >= needed_is[z]} == m:
            power[g] = power_is[g]
        elif inside < min((needed_is[z] for z in targets if z not in m), default=inside + 1):
            power[g] = inside
    needed = {}
    for z in targets:
        out = [power_is[g] for g in person if g not in may[z]]
        n = max(out) + 1 if out else 0
        if {g for g in person if power_is[g] >= needed_is[z]} == may[z]:
            needed[z] = needed_is[z]
        elif n <= min((power_is[g] for g in may[z]), default=n) and n <= at_most:
            needed[z] = n
    for p, n in ((power, needed_is), (power_is, needed)):
        if len(p) == len(person) and len(n) == len(targets) and fits(p, n):
            solutions.append((sum(p[g] != power_is[g] for g in person) + sum(n[z] != needed_is[z] for z in targets),
                              dict(p), dict(n)))
    for groups_first in (True, False):
        power, needed = dict(new_p), dict(new_n)
        for part in ("groups", "channels") if groups_first else ("channels", "groups"):
            if part == "groups":
                for g, m in person.items():
                    if {z for z in targets if power_is[g] >= needed[z]} == m:
                        power[g] = power_is[g]
            else:
                for z in targets:
                    if {g for g in person if power[g] >= needed_is[z]} == may[z]:
                        needed[z] = needed_is[z]
        if fits(power, needed):
            solutions.append((sum(power[g] != power_is[g] for g in person) + sum(needed[z] != needed_is[z] for z in targets),
                              power, needed))
    _, power, needed = min(solutions, key=lambda x: x[0])
    return power, needed


# ---------------------------------------------------------------------------------------------
# Rangfolge: Die Servergruppen stehen in Stufen (oben stark, unten Guest). Daraus rechnet der Bot alle Zahlen: Reinkommen
# und Hochladen gelten für eine Stufe und alles darüber, Verschieben, Werfen und Bannen nur für tiefere Stufen.
# Gruppen, die überall hindürfen (Reinkommen ab 75), stehen fest oben und bleiben, wie sie sind.
# ---------------------------------------------------------------------------------------------

TOP_FIXED = 75          # ab dieser Reinkommen-Power steht eine Gruppe fest ganz oben (Admins, „Kommt in jeden Channel“)
LEVELS_MAX = 70  # höchster Wert, den eine Stufe bekommt; darüber liegen nur die festen Gruppen


def levels_values(count):
    """Werte der Stufen von oben nach unten, die unterste bekommt 0. Höchstens STUFEN_HOECHSTENS, immer verschieden."""
    if count <= 1:
        return [0] * count
    step = max(1, min(10, LEVELS_MAX // (count - 1)))
    return [step * (count - 1 - i) for i in range(count)]


def compute_ranking(levels, groups, channels, fixed, room=None):
    """
    stufen: Liste von Listen mit Gruppen-Schlüsseln, oben zuerst (ohne die festen Gruppen). gruppen: Schlüssel -> Gruppe
    (ausgelesen, mit "rechte"), auch Channelgruppen. kanaele: ausgelesene Channels. fest: Schlüssel der festen Gruppen.
    Gibt {Schlüssel: {Recht: Wert oder None}} zurück. Was ein Channel oder eine Gruppe bisher erlaubte bzw. traf,
    bleibt so nah wie möglich: Ein Channel gilt ab der untersten Stufe, die bisher hinein durfte (wer jetzt darüber steht,
    darf mit). Eine Gruppe trifft ab der obersten Stufe unter ihr, die sie bisher treffen konnte.
    """
    values = levels_values(len(levels))
    level_from = {k: i for i, st in enumerate(levels) for k in st}
    wanted = {}

    def to_set(k, perm, w):
        wanted.setdefault(k, {})[perm] = w if w else None

    def value(g, perm):
        return permission_value(g, perm)

    # Reinkommen und Hochladen
    for _, _, power, needed, _ in CHANNEL_LADDERS:
        for k, i in level_from.items():
            to_set(k, power, values[i])
        for channel in channels:
            if channel.get("default") and power == "i_channel_join_power":
                to_set(channel["key"], needed, 0)
                continue
            may = [level_from[k] for k in level_from if value(groups[k], power) >= value(channel, needed)]
            if may:
                to_set(channel["key"], needed, values[max(may)])
            else:
                # Bisher nur die festen Gruppen: bleibt so, aber sicher über allen Stufen
                to_set(channel["key"], needed, max(value(channel, needed), (values[0] if values else 0) + 1))

    # Verschieben, Rauswerfen, Bannen
    for _, _, _, power, needed, _ in TARGET_PERMISSIONS:
        for k, i in level_from.items():
            to_set(k, needed, values[i])
        for k in fixed:
            if value(groups[k], needed) < TOP_FIXED:
                to_set(k, needed, TOP_FIXED)   # feste Gruppen trifft keine Stufe
        for k, g in groups.items():
            if k in fixed or g.get("protected"):
                continue
            p = value(g, power)
            if g["kind"] == "Server" and k not in level_from:
                continue
            own = level_from.get(k, -1)
            traf = [level_from[z] for z in level_from if p > 0 and p >= value(groups[z], needed) and level_from[z] > own]
            if g["kind"] == "Channel" and not p:
                continue
            to_set(k, power, max(values[min(traf)], 1) if traf else 0)
    # Der Besitzer eines eigenen Raums (Channelgruppe) wirft alle, die selbst niemanden aus Channels werfen dürfen:
    # die unteren Stufen, in denen keine Gruppe Rauswerf-Power hat.
    if room and room in groups:
        power = "i_client_kick_from_channel_power"
        def kick(k):
            return (wanted[k][power] or 0) if power in wanted.get(k, {}) else value(groups[k], power)

        without = [i for i in range(len(levels)) if not any(kick(k) for k in levels[i])]
        bottom = len(levels)
        while bottom - 1 in without:
            bottom -= 1
        to_set(room, power, max(values[bottom], 1) if bottom < len(levels) else 0)
    return wanted


def check_ranking(levels, wanted, groups, channels, fixed):
    """
    Prüft ein Ergebnis von rangfolge_rechnen und gibt eine Liste von Fehlern zurück (leer = alles gut):
    Werte fallen von oben nach unten, keine Stufe trifft die eigene oder eine höhere oder eine feste Gruppe, und jeder
    Channel lässt genau eine Stufe und alles darüber hinein.
    """
    error = []

    def w(k, perm):
        if k in wanted and perm in wanted[k]:
            return wanted[k][perm] or 0
        return permission_value(groups.get(k) or next(x for x in channels if x["key"] == k), perm)

    level_from = {k: i for i, st in enumerate(levels) for k in st}
    for _, _, power, needed, _ in CHANNEL_LADDERS:
        for channel in channels:
            join = sorted(level_from[k] for k in level_from if w(k, power) >= w(channel["key"], needed))
            if join and set(join) != set(range(max(join) + 1)):
                error.append(f"{channel['name']}: keine Leiter bei {power}")
    for _, _, _, power, needed, _ in TARGET_PERMISSIONS:
        for k, i in level_from.items():
            p = w(k, power)
            for z, j in level_from.items():
                if p > 0 and p >= w(z, needed) and j <= i:
                    error.append(f"{groups[k]['name']} trifft {groups[z]['name']} ({power}), steht aber nicht darunter")
            for z in fixed:
                if p > 0 and p >= w(z, needed):
                    error.append(f"{groups[k]['name']} trifft die feste Gruppe {groups[z]['name']} ({power})")
    return error
