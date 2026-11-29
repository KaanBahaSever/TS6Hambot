# TS6Hambot

An admin bot for **TeamSpeak 6** servers with a web dashboard. It talks to the server through the TS6 **Web Query**
and needs nothing but Python 3.10 or newer (standard library only, no packages to install).

🇩🇪 [Deutsche Anleitung](README.de.md)

> **Beta.** Feedback and bug reports are welcome in the issues.

## What it does

- **Dashboard** with accounts for you and your friends: who is online, statistics, activity log, channels and groups
- **AFK mover**, **welcome message**, **own rooms** (a button channel creates a room per person), **new channel template**
- **Ranks** by online time, with badges, set up by a wizard
- **Permissions like on Discord**: per group what it may do, a group hierarchy, channel permissions in plain language
- **Game servers**: status channel, start/restart/stop via TeamSpeak or the dashboard (Pterodactyl, Pelican,
  Kinetic or your own script)
- **Music bot rules** and **Twitch live announcements**
- **Security**: protected groups, a trap group that kicks whoever hands it out, sign-in limits, strict browser security
- **English and German**, per account. More languages: see [Languages](#languages)

## Install

You need a TeamSpeak 6 server with the Web Query switched on and its API key. Pick one way:

### Docker Compose (TeamSpeak server and bot together)

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git && cd TS6Hambot
cp .env.example .env          # put a random TS_API_KEY in it (see the file)
docker compose up -d
docker compose logs hambot    # address and one-time code are at the top
```

### Pterodactyl / Pelican

Import `pterodactyl/egg-ts6hambot.json` as an egg, create a server with it and set **HAMBOT_REPO** to this
repository. Start it: the console shows the address and a one-time code. **Automatically update** (on by default)
fetches the newest version on every start.

### Plain Python

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git && cd TS6Hambot
python start.py
```

## First start

The console shows a block with the dashboard address and a **one-time code** (valid for 24 hours). Open the address,
sign in as `admin` with the code, set your own password and follow the setup: language, prepare the TS server,
connect, pick features. The browser warns once because the bot signs its own certificate; compare the fingerprint
from the console.

Forgot your password? Type `reset-password admin` in the bot console, or let the bot send a code via TeamSpeak
(*My account → Link with TeamSpeak*).

## Updates

The bot checks GitHub once a day for a new release (*Admin → Connection*, can be switched off). If there is one,
you see a notice in the dashboard and the console with the steps for your installation:

- **Docker:** `docker compose pull && docker compose up -d` (or `docker compose build` if you build locally)
- **Pterodactyl:** restart the server (with *Automatically update* on)
- **Python:** `git pull`, then start again

Before the first start of a new version the bot copies `manage.json` and `daten.json` into the folder
`sicherungen` (the 5 newest are kept). Settings, accounts, online times and ranks are never part of the repository,
so an update does not touch them.

## Your data

| File | What |
|---|---|
| `manage.json` | settings, accounts (passwords only as PBKDF2 hashes), API keys |
| `daten.json` | online times, ranks, open rooms |
| `webseite_*.pem` | certificate of the dashboard |
| `sicherungen/` | copies from before updates |

They are readable only by the bot's user and listed in `.gitignore`. Keep them private.

## Languages

Texts live in `sprachen/<code>.json` with the German text as key. To add a language, copy `sprachen/en.json`
(for example to `fr.json`), set `"_name"` and translate the right-hand side. Keep `{placeholders}` as they are.
`python werkzeuge/sprachen.py fr` lists what is still missing. Pull requests welcome.

## License

[Open Software License 3.0](LICENSE) (OSL-3.0). Fonts: Inter and Inter Tight, SIL Open Font License
(`hambot/web/statisch/schriften`).
