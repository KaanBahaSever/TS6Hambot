#!/usr/bin/env python3
"""
TS6Hambot, an admin bot for a TeamSpeak 6 server.

The bot talks to the TS server via the Web Query (HTTP with API key) and
  1. moves idle people to the AFK channel and brings them back when they are active again,
  2. moves the music bot back to its home channel when it is alone or plays nothing,
  3. greets everyone who joins the server with a private message,
  4. shows game servers (Steam games, Minecraft) with player count as channel names and starts them via a panel or
     an own script when someone joins a control channel,
  5. offers a dashboard with password: who is where, move people, assign groups, start game servers,
  6. counts everyone's online time and gives ranks for it (server groups with just a badge, e.g. “Legend · 1000 h”),
  7. creates an own room for everyone who joins the button channel “➕ Own channel” and deletes it when it is empty.

The settings are in manage.json, created at the first start. What the bot remembers (online times, own rooms) is in
data.json. Only modules from the Python standard library are used, pip is not needed.
"""
from hambot.startup import main

if __name__ == "__main__":
    main()
