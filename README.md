# TS6Hambot

Admin bot with a web dashboard for your **TeamSpeak 6** server.

[![Version 1.2.0 beta](docs/badges/version.svg)](https://github.com/NennMichSchinken/TS6Hambot/releases)
[![License OSL-3.0](docs/badges/license.svg)](LICENSE)
[![Python 3.10+](docs/badges/python.svg)](https://www.python.org/downloads/)
[![No dependencies](docs/badges/dependencies.svg)](https://docs.python.org/3/library/)
[![TeamSpeak 6](docs/badges/teamspeak.svg)](https://github.com/teamspeak/teamspeak6-server)

**[▶ Live demo](https://nennmichschinken.github.io/TS6Hambot/)** · 🇩🇪 [Deutsche Anleitung](README.de.md)

<a href="docs/screenshots/overview.png"><img src="docs/screenshots/overview.png" alt="Overview: who is online, online today, game servers" width="100%"></a>

<table>
  <tr>
    <td width="50%"><a href="docs/screenshots/groups.png"><img src="docs/screenshots/groups.png" alt="Groups"></a><br><sub>Groups</sub></td>
    <td width="50%"><a href="docs/screenshots/ranks.png"><img src="docs/screenshots/ranks.png" alt="Ranks"></a><br><sub>Ranks</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/screenshots/game-servers.png"><img src="docs/screenshots/game-servers.png" alt="Game servers"></a><br><sub>Game servers</sub></td>
    <td width="50%"><a href="docs/screenshots/setup.png"><img src="docs/screenshots/setup.png" alt="Setup in the browser"></a><br><sub>Setup in the browser</sub></td>
  </tr>
</table>

> **Beta.** Feedback and bug reports are welcome in the issues.

## Features

- **Dashboard** for you and your friends: who is online, statistics, activity log
- **AFK mover**, **welcome message**, **own rooms** per person, template for new channels
- **Ranks** by online time, with badges, set up by a wizard
- **Permissions in plain words**: what each group may do, group order, and who may join, talk or upload in a channel,
  without permission values or power numbers
- **Game servers**: status channel, start, restart and stop from TeamSpeak or the dashboard
  ([Pterodactyl](https://pterodactyl.io), [Pelican](https://pelican.dev), [Kinetic](https://kineticpanel.net) or your own script)
- **Music bot rules** and **Twitch live announcements**
- **English and German**, per account ([add a language](#languages))

## Install

You need a [TeamSpeak 6 server](https://github.com/teamspeak/teamspeak6-server) with the Web Query switched on. Pick one way.

### Docker Compose (TeamSpeak and bot together)

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git
cd TS6Hambot/install/docker
cp .env.example .env          # put a random TS_API_KEY in it, see the file
docker compose up -d
docker compose logs hambot    # address and one-time code are at the top
```

### Pterodactyl / Pelican

1. Import `install/pterodactyl/egg-ts6hambot.json` as an egg.
2. Create a server with it. **HAMBOT_REPO** already points to this repository.
3. Start it. The console shows the address and a one-time code.

### Python

```sh
git clone https://github.com/NennMichSchinken/TS6Hambot.git
cd TS6Hambot
python start.py
```

## First start

1. Open the address from the console. The browser warns once because the bot signs its own certificate:
   compare the fingerprint from the console.
2. Sign in as `admin` with the one-time code (valid for 24 hours) and set your own password.
3. The setup guides you through the rest: language, prepare the TS server, connect, pick features.

Forgot your password? Type `reset-password admin` in the bot console, or let the bot send a code via TeamSpeak
(*My account → Link with TeamSpeak*).

## Updates

The bot checks GitHub once a day and shows a notice in the dashboard and the console
(*Admin → Connection*, can be switched off).

| Installation | Update |
|---|---|
| Docker | `git pull`, then in `install/docker`: `docker compose up -d --build` |
| Pterodactyl | Set *Automatically update* to 1 (off by default), then restart the server |
| Python | `git pull`, then start again |

Before a new version starts, the bot copies `manage.json` and `data.json` to `backups/` (the 5 newest stay).
Coming from 1.0.0: the bot switches the old German names over by itself, online times, ranks and accounts stay.
Import the Pterodactyl egg once more.

## Your data and security

| File | What |
|---|---|
| `manage.json` | settings, accounts, API keys |
| `data.json` | online times, ranks, open rooms |
| `web_cert.pem`, `web_key.pem` | certificate of the dashboard |
| `backups/` | copies from before updates |

- Only the bot's user can read these files, and they are in `.gitignore`. Updates don't touch them.
  In Docker they live in the volume `hambot-data`.
- Passwords are stored only as PBKDF2 hashes.
- The dashboard runs only on https (TLS 1.2 or newer), with a strict Content Security Policy and sign-in limits
  per address and per account.

## Languages

English is built into the code, German is in `languages/de.json`. To add a language:

```sh
python tools/languages.py fr
```

This creates `languages/fr.json` with a short guide at the top and all texts grouped by page (menu, channels,
groups, game servers, …), the translations lined up in one column:

```json
  "Menu, page frame and sign-in": {
    "Save":                                             "Enregistrer",
    "Turn on {name}":                                   "",
```

Write the translation between the empty quotes on the right, the English on the left stays. Keep `{placeholders}`
like `{name}` and HTML like `<b>…</b>`, you may move them within the sentence. In the text use typographic quotes
like ’ “ ” « », straight `'` and `"` only where the English has them; a translation that doesn't fit shows in English.
Empty quotes show the English text, so you can translate bit by bit. Running the command again counts what is still
missing per page and points to a missing comma or quote. Restart the bot, then pick the language under *My account*.
Pull requests welcome.

This works with the Python install. With Docker and with auto-update on Pterodactyl the `languages` folder is replaced
by updates, so a file you add there yourself is gone after the next update. Send it in as described below, then it
comes with the next update for everyone.

### Translate without Python

1. Open [`languages/template.json`](https://github.com/NennMichSchinken/TS6Hambot/blob/main/languages/template.json) and click *Download raw file*.
2. Rename it to the code of your language, e.g. `fr.json`.
3. Open it in a plain text editor (Notepad, Notepad++, VS Code, not Word), write the name of your language in
   `_name` and the translations between the empty quotes.
4. Send the file as an [issue](https://github.com/NennMichSchinken/TS6Hambot/issues) or pull request. With the next
   update everyone gets the new language.

## Design for the TeamSpeak client

[Hambot Aurora](theme/) is a theme for the TeamSpeak 6 client in the style of the dashboard: dark surfaces, the dot
grid and a soft aurora in six accent colours. It works without the bot too. Download `hambot-aurora-theme.zip` from
the [latest release](https://github.com/NennMichSchinken/TS6Hambot/releases/latest), the steps and more pictures are
on the [theme's page](theme/README.md).

[![TeamSpeak 6 with Hambot Aurora in Pink](theme/images/chat.png)](theme/README.md)

## License

[Open Software License 3.0](LICENSE) (OSL-3.0). Fonts: Inter and Inter Tight, SIL Open Font License
(`hambot/web/static/fonts`).
