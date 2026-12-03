# Security notes

Known limits that are accepted on purpose, with the reason. Everything else found in reviews is fixed; the tests for
it are in `tests/test_security.py`.

## Accepted

**Web Query key readable in the Docker volume.** In the Docker setup `query-key.pem` (key of the Web Query certificate)
is readable for all users inside the `ts-cert` volume (0644), because the TeamSpeak container runs as another user and
must read it. The volume is only mounted into the three containers of this setup (`prepare` writes it, `teamspeak` and
`hambot` read only), never published. Outside Docker the key stays 0600. A shared group ID for both containers would
allow 0640, but depends on the user the TeamSpeak image runs as.

**Panel and script addresses may be in the own network or on this machine.** Game panels (Pterodactyl, Pelican,
Kinetic) and start scripts often run on the same machine or in the same network, so blocking these addresses would
break the usual setup. What is refused (since 1.1.2, `hambot/games.py`, `_resolve`): `user:password@`, link-local and
cloud metadata addresses, `0.x` and multicast, also hidden in IPv6. The bot connects to exactly the checked address (no
DNS rebinding), only over https with the certificate checked, so a key can't reach a local service under a foreign
name. Only the admin account may enter or change these addresses (checked on the server), and a saved API key is only
sent to a new address if it is entered again.

**Music bot recognised by part of its name.** Convenient (settings: “Part of the name is enough”), but anyone can call
themselves like the music bot. That's why the name is never used for security decisions: the trap ignores it, only
the bot's own group and admins via “Only via this website” are spared.

**TeamSpeak image `latest`.** Gets TeamSpeak's security updates with every `docker compose pull`. Pin a version in
`install/docker/docker-compose.yml` if the setup must stay exactly the same.

**Self-signed website certificate.** The browser warns once; compare the fingerprint from the console. HSTS is off for
it (otherwise “continue anyway” would be gone for a year) and only switched on with `"hsts": true` under `website` in
`manage.json`, for a real certificate (e.g. Let's Encrypt behind a proxy).

**Older password hashes.** Hashes from before 1.0.2 (300000 rounds) stay valid and are renewed with 600000 rounds at
the next sign-in. Until then signing in to such an account answers a little faster than for an unknown name.
Passwords set before 1.0.2 may be shorter than the 12 characters asked for now.

## Reporting

Please report security problems privately via GitHub (Security → Report a vulnerability), not as a public issue.
