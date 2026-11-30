# Own icons

You can put your own icons for the dashboard here, as PNG (ideally 64 × 64 pixels). They are deliberately **not in the
repo**: everyone puts their own here, Git leaves them alone (`.gitignore`). If a picture is missing, the website uses
its built-in icon. Restart the bot after uploading.

The bot looks for these names:

| File | What for |
|---|---|
| `logo.png` | Logo of the website (top left, sign-in, browser tab) |
| `overview.png`, `channels.png`, `game_servers.png`, `music_bot.png`, `groups.png`, `statistics.png`, `activity.png`, `settings.png`, `accounts.png`, `account.png` | Menu of the website |
| `admin.png`, `member.png`, `friends.png`, `dj.png`, `guest.png`, `bots.png` | Server groups, by parts of the name (admin, member, friend, dj, guest/gast, bot) |
| `afk.png`, `music_bot.png`, `upload.png`, `game_servers.png`, `bots.png`, `channels.png` | Channels, by parts of the name (afk, music/musik/🎵, upload, game/spiele, bot, otherwise channels) |
| `rank1.png` … `rank9.png` | Templates only: the rank wizard offers them for download. TeamSpeak takes icons only up to **8 KB**. |

The German file names from versions before 1.0.1 (`uebersicht.png`, `spieleserver.png`, `musikbot.png`,
`gruppen.png`, `rang1.png` …) still work as long as there is no file with the new name.

The badges of the ranks come via the wizard under **Bot → Ranks**: upload the same files there that you uploaded as
icons in the TS program. TeamSpeak recognizes an icon by the checksum of the file.

The bot creates `ts_<number>.png` itself. The number is the checksum of the file, exactly the one TeamSpeak knows too.
Please don't delete them, otherwise the dashboard shows no badge for that rank anymore (in TeamSpeak it stays). Then
upload it again in the wizard with **Change icon**.
