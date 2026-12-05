# Changelog

What changed in each version, newest first. The dashboard shows these entries too: click the version number at the
bottom of the menu.

## 1.2.0 (Beta) · 2026-12-05

### New
- Theme for the TeamSpeak 6 client: [Hambot Aurora](https://github.com/NennMichSchinken/TS6Hambot/tree/main/theme) brings the dashboard's look to
  TeamSpeak, with dark surfaces, the dot grid and a soft aurora in six accent colours. Download
  `hambot-aurora-theme.zip` from the [release on GitHub](https://github.com/NennMichSchinken/TS6Hambot/releases/latest).
- Translate without Python: `languages/template.json` holds every text with empty quotes and a short guide. Download
  it, rename it to your language (e.g. `fr.json`), fill it in with a plain text editor and send it as an issue or pull
  request.

### Improved
- Language files are grouped by page in menu order (menu, channels, groups, game servers, …), with a short guide at
  the top and every translation in the same column, so it is easy to see what is still missing.
- `python tools/languages.py <code>` counts the missing texts per page and points to the line of a missing comma or
  quote instead of overwriting a broken file. It writes the file only once it is complete and lists every
  translation it removes because the code no longer has its English text.

### Security
- Translations come from outside now, so each one is checked before it is used: it may only use the `{placeholders}`
  of the English text, without attributes, keys or formats of its own (they could have read settings or built huge
  texts), and no extra `<` `>` `"` `'` that could open a tag or end an attribute. A straight apostrophe becomes ’.
  A translation that doesn't fit, or fails while it is filled in, shows in English.
- A broken language file is skipped and the console names the line and column. So is one bigger than 2 MB or nested
  too deeply, instead of stopping the bot.

## 1.1.2 (Beta) · 2026-12-03

### New
- Music bot page: says that TS6Hambot brings no music bot of its own and only looks after the one on your server.
  Without a music bot there is one setup card instead of empty status cards.
- Recommended music bot: [Panda](https://github.com/KaanBahaSever/panda) by Kaan Baha Sever, with the steps to set it
  up. TS6Hambot only links to Panda and never controls it, the music stays in Panda.

### Security
- Panel and script keys only go to checked addresses: https with a host name, no `user:password@`, no link-local or
  cloud metadata addresses (`169.254.x`, `fe80::`, Alibaba, Azure, AWS IPv6), no `0.x` and no multicast, also when
  hidden in an IPv6 address. Your own network and this machine stay allowed, panels often run there.
- The bot connects to exactly the address it checked, so the name can't point elsewhere a second later (DNS
  rebinding). A name that can't be found is now an error instead of being tried anyway.
- Panel server IDs are checked before they go into the address. Such setup mistakes now say what is wrong instead of
  “did not answer”.

### Fixed
- Music bot page: an admin saw “An admin can set it up here.” while the bot was not connected to the TS server.

### Thanks
- To [Kaan Baha Sever](https://github.com/KaanBahaSever) for the permission to recommend Panda here.

## 1.1.1 (Beta) · 2026-12-03

### Fixed
- Changelog: the page behind it no longer scrolls along while it is open.
- Changelog: after opening it through a link, the page could stay locked once it was closed.
- The version badge in the README still showed 1.0.1. It is now made from the bot's version number.

## 1.1.0 (Beta) · 2026-12-03

### New
- Light mode: under My account → Appearance choose System, Light or Dark, per account.
- Sun/moon button at the top right of every page: switches between light and dark with one click.
- Version number at the bottom of the menu, with a “New” chip after an update and this changelog.

### Improved
- Phone menu: a real button for screen readers, Esc closes it, it also works without JavaScript.
- Quick pick buttons wrap on small screens, wide tables scroll inside their card.
- “Online today” chart: room for the “now” label and a cleaner axis.
- Side panels lie above a dark layer on medium-wide screens instead of squeezing the cards.
- The + between ranks stays visible on touch screens.
- Number fields with arrows accept 0.5 and 0,5, whole-number fields stay whole.
- One broken game server no longer stops the status of all others.
- The rest of the German texts in the code can now be translated.

### Security
- Passwords: 12 to 256 characters, easy-to-guess ones are refused, stored with PBKDF2 (600,000 rounds). Older
  passwords are renewed at the next sign-in.
- Failed sign-ins are limited per address and per account; one-time codes are salted and work only once.
- Deleting an account or changing a password signs it out everywhere. Start passwords must be changed first.
- Friend accounts can’t assign server groups that can change the server.
- Forms only count from the dashboard itself (Origin and Sec-Fetch-Site checked); oversized forms are refused.
- manage.json and data.json are saved safely in one step, so a crash can’t leave half a file.
- Saved API keys only stay with the same server address.
- Game servers: the search in the internal network only runs when it is switched on for that server.
- Unencrypted Web Query connections only go into the own network.
- Trap: a nickname can’t blame someone else any more, a music-bot-like nickname no longer escapes it, groups created
  later are protected, and switching it off takes back the assign power.
- Answers of the TS server, Twitch, GitHub and game servers are size-limited and checked.
- No Server header and no details for visitors on errors. HSTS only when switched on.
- Pterodactyl egg: automatic updates off by default, safer update script.

### Thanks
- To [Kaan Baha Sever](https://github.com/KaanBahaSever), maker of the music bot
  [Panda](https://github.com/KaanBahaSever/panda), for the security and UI review most of this version is based on.

## 1.0.1 (Beta) · 2026-11-30

### Improved
- Code, settings and data use English names now; German is a translation (languages/de.json). Older settings are
  renamed automatically at the start, after a backup.
- README with screenshots and a demo of the dashboard on GitHub Pages.
- English dashboard texts throughout, German leftovers translated.

### Fixed
- Fonts, links that open side panels without JavaScript and a few texts that stayed German.

## 1.0.0 (Beta) · 2026-11-29

### New
- First public version: dashboard with overview, statistics, activity, channels, groups, game servers, music bot,
  features (AFK, welcome, own rooms), ranks, Twitch, trap and accounts for friends.
