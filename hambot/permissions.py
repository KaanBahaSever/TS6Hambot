"""Permissions of server groups and channels: switches, levels and ladders (power against needed power)."""

from .i18n import mark


# Groups with this protection (i_group_needed_member_add_power/remove_power) can't be assigned by hand by anyone, not
# even a Server Admin (75). Only the bot does that, whose Web Query has full power, and the website through it.
PROTECTION_ONLY_BOT = 100
# This much “kick power” the owner of an own room gets. Whoever needs more to be kicked
# (i_client_needed_kick_from_channel_power, usually 50 or more for admins) stays inside.
ROOM_KICK_POWER = 25
# Channel group for the owner of an own room. Created in the bot's language (tr_bot), then found by its saved ID;
# without one by its name in any language.
OWNER_GROUP = mark("Room owner")

# What the owner may do in their room (ticks under Bot → Features → Own rooms) and which TS permissions belong to it.
# Same permissions in two entries have the same value.
OWNER_PERMISSIONS = [
    ("rename", mark("Rename the room, change topic and description"),
     {"b_channel_modify_name": 1, "b_channel_modify_topic": 1, "b_channel_modify_description": 1, "i_channel_modify_power": 25}),
    ("password", mark("Set a password"), {"b_channel_modify_password": 1, "i_channel_modify_power": 25}),
    ("places", mark("Set the max. number of people"), {"b_channel_modify_maxclients": 1, "i_channel_modify_power": 25}),
    ("kick", mark("Kick people from the room (not admins)"), {"i_client_kick_from_channel_power": ROOM_KICK_POWER}),
]

# Permissions like on Discord (Groups page). Switches: key, text, area and the TS permissions set when turning on.
# Whether a switch is on is decided by its first permission (at least this value). Turning off removes its permissions
# again, unless another switch that is on needs them too. If the value has LIKE_GUEST with it, turning off sets the
# value of Guest, because without the permission nothing would work anymore (e.g. seeing nobody).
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
# Who may upload where is in the channel permissions (Channels page), see CHANNEL_LADDERS.
]
# How much someone may upload, per server group in MB. Empty means unlimited (-1).
FILE_LIMITS = [("i_ft_max_file_size_mb", mark("Largest file")), ("i_ft_quota_mb_upload_per_client", mark("Total upload"))]
# Channel groups get the same switches as the room owner. Kicking is in the ticks below.
CHANNEL_TEXTS = {"rename": mark("Rename the channel, change topic and description")}
CHANNEL_SWITCH = [(k, CHANNEL_TEXTS.get(k, text), "channel", permissions) for k, text, permissions in OWNER_PERMISSIONS
                    if k != "kick"]
# Who may move, kick or ban whom: at every group the groups it hits are ticked. TeamSpeak only knows numbers for that (A
# hits B if A's power >= needed power of B), the bot computes them. Key, text, verb for messages, power, needed power,
# permissions that belong to it as long as the group hits someone.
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

# Server groups with one of these rights can change the server itself (permissions, groups, privilege keys, server
# settings). The bot assigns groups as serveradmin, so TeamSpeak doesn't check any power then: only the admin account
# may give or take such a group on the website, never a friend account.
ADMIN_POWERS = ("i_permission_modify_power", "i_group_modify_power", "i_client_permission_modify_power",
                "i_channel_permission_modify_power", "i_server_group_modify_power")
ADMIN_RIGHTS = ("b_serverinstance_", "b_virtualserver_modify_", "b_virtualserver_token_", "b_virtualserver_servergroup_",
                "b_virtualserver_channelgroup_", "b_virtualserver_permission_", "b_virtualserver_stop",
                "b_virtualserver_delete")
ADMIN_ADD_POWER = 75   # assigning groups from here on: as strong as the default Server Admin


def grants_admin(permissions):
    """True if a server group with these permissions ({permsid: {"permvalue": …}}) can change the server."""
    def value(perm):
        try:
            return int((permissions.get(perm) or {}).get("permvalue") or 0)
        except (TypeError, ValueError):
            return 0
    if any(value(p) > 0 for p in ADMIN_POWERS) or value("i_group_member_add_power") >= ADMIN_ADD_POWER:
        return True
    return any(p.startswith(ADMIN_RIGHTS) and value(p) > 0 for p in permissions)

# Channel permissions (Channels page): who may enter which channel and where uploading is allowed. Here too TeamSpeak
# only compares numbers, power of the group against needed power of the channel. The bot converts the ticks of all
# channels into levels as above. Key, text, power, needed power, highest level when converting. For joining the levels
# go up to 75, so a group with the switch “Joins every channel” (75) really gets in everywhere.
CHANNEL_LADDERS = [
    ("join", mark("Who may join"), "i_channel_join_power", "i_channel_needed_join_power", 75),
    ("upload", mark("Who may upload"), "i_ft_file_upload_power", "i_ft_needed_file_upload_power", 100),
]
# Templates for filling in the ticks of a channel: "everyone", "without_guest" (everyone except Guest and the ranks) or
# "none" (only who always may). silent: nobody may talk.
CHANNEL_TEMPLATES = [
    (mark("Public"), {"join": "everyone", "upload": "none"}),
    (mark("No guests"), {"join": "without_guest", "upload": "none"}),
    (mark("Admins only"), {"join": "none", "upload": "none"}),
    ("Upload-Channel", {"join": "everyone", "upload": "everyone"}),
    ("AFK", {"join": "everyone", "upload": "none", "silent": True}),
]
# Groups with this much power always may, their ticks are fixed (admins). A channel that needs this much is only for
# them.
ALWAYS = 100
# Needed talk power in channels where nobody should talk (e.g. AFK).
MUTED = 100
# Spacers (dividers in the channel tree), template “Locked”: for almost everything there you need more power than any
# group has, admins too (100). Whoever may not enter can't move anyone in either. Groups with the switch “Edit other
# channels” (75), i.e. the admins, may still rename and move. Permission, what it locks, value.
SPACER_LOCK = 1000
SPACER_PERMISSIONS = [
    ("i_channel_needed_join_power", mark("join and drag people in"), SPACER_LOCK),
    ("i_channel_needed_modify_power", mark("edit and move (except admins)"), 75),
    ("i_channel_needed_delete_power", mark("delete"), SPACER_LOCK),
    ("i_ft_needed_file_upload_power", mark("upload"), SPACER_LOCK),
    ("i_ft_needed_file_browse_power", mark("browse files"), SPACER_LOCK),
]


def is_separator(name):
    """Groups without letters and digits in the name (e.g. “━━━━━”) only separate the group list in the TS program."""
    return not any(z.isalnum() for z in str(name))


def guest_missing(guest, group):
    """
    The permissions Guest has and another group doesn't. Without the permissions that belong to the group itself (icon,
    sorting, who may assign it) and without those the page computes from the ticks “whom to move, kick, ban”. “Take over
    missing Guest permissions” does not take those over.
    """
    own = {"i_icon_id", "b_group_is_permanent"} | {p for _, _, _, power, needed, _ in TARGET_PERMISSIONS for p in (power, needed)}
    return sorted(p for p, w in guest["permissions"].items() if p not in group["permissions"] and p not in own
                  and not p.startswith("i_group_") and w.get("permnegated") != "1")


def permission_value(group, perm):
    """Value of a permission of a read group as a number. 0 if the group does not set it or negates it."""
    p = group["permissions"].get(perm)
    if not p or p.get("permnegated") == "1":
        return 0
    try:
        return int(p.get("permvalue") or 0)
    except ValueError:
        return 0


def on_value(value):
    """The value of a switch permission when turning on (with (value, LIKE_GUEST) the first part)."""
    return value[0] if isinstance(value, tuple) else value


def switch_on(group, permissions):
    """A switch counts as on if the group has its first permission with at least its value."""
    perm, value = next(iter(permissions.items()))
    return permission_value(group, perm) >= on_value(value)


class Unsuitable(Exception):
    """
    The ticks can't be converted into TeamSpeak numbers. args: (group a, group b, target only at a, target only at b).
    """


def compute_levels(targets, person, at_most=100):
    """
    Converts who may hit whom (who: group -> set of target groups) into TeamSpeak numbers. TeamSpeak only compares power
    with needed power, so the sets have to nest: whoever hits more groups also hits all that another one hits. Returns
    (power per group, needed power per target). Targets nobody hits get the highest level (at most 100, the bot's Web
    Query still manages that).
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
    Like compute_levels, for the channel permissions: who = group -> set of channels it may enter. Here power >= needed
    power is enough (also 0 >= 0), so a channel everyone may enter needs nothing at all. Existing numbers stay where
    they already fit, so as little as possible changes. Returns (power per group, needed power per channel).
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
    # Take back old numbers where they fit the new ones: once first at the groups, once first at the channels. Plus, if
    # possible, change only the groups or only the channels. Of those, whatever changes the least.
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
# Ranking: the server groups are in levels (strong on top, Guest at the bottom). From that the bot computes all numbers:
# joining and uploading apply to a level and everything above, moving, kicking and banning only to lower levels. Groups
# that may go everywhere (joining from 75) sit fixed on top and stay as they are.
# ---------------------------------------------------------------------------------------------

TOP_FIXED = 75          # from this join power on a group sits fixed at the very top (admins, “Joins every channel”)
LEVELS_MAX = 70  # highest value a level gets; only the fixed groups are above it


def levels_values(count):
    """Values of the levels from top to bottom, the lowest gets 0. At most LEVELS_MAX, always different."""
    if count <= 1:
        return [0] * count
    step = max(1, min(10, LEVELS_MAX // (count - 1)))
    return [step * (count - 1 - i) for i in range(count)]


def compute_ranking(levels, groups, channels, fixed, room=None):
    """
    levels: list of lists with group keys, top first (without the fixed groups). groups: key -> group (read, with
    "permissions"), channel groups too. channels: read channels. fixed: keys of the fixed groups. Returns {key:
    {permission: value or None}}. What a channel or group allowed or hit so far stays as close as possible: a channel
    applies from the lowest level that could enter so far (whoever is above it now may come along). A group hits from
    the highest level below it that it could hit so far.
    """
    values = levels_values(len(levels))
    level_from = {k: i for i, st in enumerate(levels) for k in st}
    wanted = {}

    def to_set(k, perm, w):
        wanted.setdefault(k, {})[perm] = w if w else None

    def value(g, perm):
        return permission_value(g, perm)

    # joining and uploading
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
                # So far only the fixed groups: stays like that, but surely above all levels
                to_set(channel["key"], needed, max(value(channel, needed), (values[0] if values else 0) + 1))

    # moving, kicking, banning
    for _, _, _, power, needed, _ in TARGET_PERMISSIONS:
        for k, i in level_from.items():
            to_set(k, needed, values[i])
        for k in fixed:
            if value(groups[k], needed) < TOP_FIXED:
                to_set(k, needed, TOP_FIXED)   # no level hits fixed groups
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
    # The owner of an own room (channel group) kicks everyone who may not kick anyone out of channels themselves: the
    # lower levels in which no group has kick power.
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
    Checks a result of compute_ranking and returns a list of errors (empty = all fine): values fall from top to bottom,
    no level hits its own or a higher or a fixed group, and every channel lets in exactly one level and everything
    above.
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
                error.append(f"{channel['name']}: no ladder at {power}")
    for _, _, _, power, needed, _ in TARGET_PERMISSIONS:
        for k, i in level_from.items():
            p = w(k, power)
            for z, j in level_from.items():
                if p > 0 and p >= w(z, needed) and j <= i:
                    error.append(f"{groups[k]['name']} hits {groups[z]['name']} ({power}) but is not below it")
            for z in fixed:
                if p > 0 and p >= w(z, needed):
                    error.append(f"{groups[k]['name']} hits the fixed group {groups[z]['name']} ({power})")
    return error
