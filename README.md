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
cd install/docker && cp .env.example .env          # put a random TS_API_KEY in it (see the file)
docker compose up -d
docker compose logs hambot    # address and one-time code are at the top
```

### Pterodactyl / Pelican

Import `install/pterodactyl/egg-ts6hambot.json` as an egg, create a server with it and set **HAMBOT_REPO** to this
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

- **Docker:** `git pull`, then in `install/docker`: `docker compose up -d --build`
- **Pterodactyl:** restart the server (with *Automatically update* on)
- **Python:** `git pull`, then start again

Before the first start of a new version the bot copies `manage.json` and `data.json` into the folder
`backups` (the 5 newest are kept). Settings, accounts, online times and ranks are never part of the repository,
so an update does not touch them.

Version 1.0.1 uses English names in `manage.json` and `data.json` and for the files in the data folder. When it
starts the first time, the bot switches older German names over by itself (after the backup), online times, ranks
and accounts stay. Pterodactyl eggs imported before 1.0.1 copy a folder that no longer exists: import the egg from
`install/pterodactyl` again.

## Your data

| File | What |
|---|---|
| `manage.json` | settings, accounts (passwords only as PBKDF2 hashes), API keys |
| `data.json` | online times, ranks, open rooms |
| `webseite_*.pem` | certificate of the dashboard |
| `backups/` | copies from before updates |

They are readable only by the bot's user and listed in `.gitignore`. Keep them private.

## Languages

The code contains the English texts. Other languages live in `languages/<code>.json`, with the English text as key.
To add a language, run `python tools/languages.py fr`: it creates `languages/fr.json` with all texts. Set `"_name"`
and translate the right-hand side, keep `{placeholders}` as they are. Running it again lists what is still missing.
Pull requests welcome.

## License

[Open Software License 3.0](LICENSE) (OSL-3.0). Fonts: Inter and Inter Tight, SIL Open Font License
(`hambot/web/static/fonts`).
