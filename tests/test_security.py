"""
Security tests: safe saving of the settings, API keys that stay with their address, answers of game servers.
Standard library only:

    python -m unittest discover -s tests -v
"""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

# The data folder has to be set before hambot is imported: tests never touch a real manage.json.
DATA = tempfile.mkdtemp(prefix="hambot-test-")
os.environ["HAMBOT_DATA"] = DATA
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hambot import common, games  # noqa: E402
from hambot.web import game_servers, settings as settings_page  # noqa: E402


def leftovers():
    return [n for n in os.listdir(DATA) if n.endswith(".new")]


class SavingSettings(unittest.TestCase):
    def setUp(self):
        common.save_settings({"website": {"accounts": [{"name": "admin", "hash": "x"}]}})

    def read(self):
        with open(common.SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)

    def test_failed_save_keeps_the_old_file(self):
        # Something that can't be written as JSON: the old code had already emptied manage.json at this point.
        with self.assertRaises(TypeError):
            common.save_settings({"website": {"accounts": []}, "broken": object()})
        self.assertEqual(self.read()["website"]["accounts"][0]["name"], "admin")
        self.assertEqual(leftovers(), [])

    def test_stop_while_swapping_keeps_the_old_file(self):
        with mock.patch.object(common.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                common.save_settings({"website": {"accounts": []}})
        self.assertEqual(self.read()["website"]["accounts"][0]["name"], "admin")
        self.assertEqual(leftovers(), [])

    def test_saving_while_another_thread_changes_the_settings(self):
        s = {"times": {str(i): {"seconds": i} for i in range(3000)}}
        stop = threading.Event()

        def change():
            i = 0
            while not stop.is_set():
                s["times"][f"n{i % 50}"] = {"seconds": i}
                s["times"].pop(f"n{(i + 25) % 50}", None)
                i += 1

        t = threading.Thread(target=change)
        t.start()
        try:
            for _ in range(30):
                common.save_settings(s)
                self.assertIn("times", self.read())
        finally:
            stop.set()
            t.join()
        self.assertEqual(leftovers(), [])

    def test_unreadable_settings_stop_the_start(self):
        with open(common.SETTINGS_FILE, "w", encoding="utf-8") as f:
            f.write('{"website": {"accou')   # half written by an old version
        with self.assertRaises(SystemExit):
            common.load_settings()
        with open(common.SETTINGS_FILE, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"website": {"accou')   # nothing overwritten


class FakePage:
    """Enough of the website for the methods under test."""
    def __init__(self, s):
        self.bot = mock.Mock()
        self.bot.s = s
        self.account = {"name": "admin"}
        self.setup_free = False
        self.checked = []

    def confirm_password(self, password):
        return True


class PanelKeyStaysWithItsAddress(unittest.TestCase):
    def setUp(self):
        self.panel = {"id": "p1", "name": "Panel", "api_url": "https://panel.example.org", "api_key": "ptlc_SECRET"}
        self.page = FakePage({"panels": [self.panel], "game_servers": []})
        self.page.bot.panel_entry = lambda pid: self.panel if pid == "p1" else None

        def check_panel(name, url, key, panel_id=None):
            self.page.checked.append((url, key))
            return {"api_url": url, "api_key": key}, None
        self.page.check_panel = check_panel

    def change(self, url, key):
        values = {"id": "p1", "password": "pw", "api_url": url, "api_key": key}
        return game_servers.GamesPages.change_panel(self.page, "change_panel", lambda n, length=200: values.get(n, ""))

    def test_new_address_without_key_is_refused(self):
        text, changed = self.change("https://evil.example.net", "")
        self.assertFalse(changed)
        self.assertEqual(self.page.checked, [])            # the saved key went nowhere
        self.assertEqual(self.panel["api_key"], "ptlc_SECRET")

    def test_same_address_keeps_the_saved_key(self):
        text, changed = self.change("https://panel.example.org/", "")
        self.assertTrue(changed)
        self.assertEqual(self.page.checked, [("https://panel.example.org", "ptlc_SECRET")])

    def test_new_address_with_new_key_works(self):
        text, changed = self.change("https://new.example.org", "ptlc_NEW")
        self.assertTrue(changed)
        self.assertEqual(self.page.checked, [("https://new.example.org", "ptlc_NEW")])


class TsKeyStaysWithItsServer(unittest.TestCase):
    FP = ":".join(["AB"] * 32)

    def save(self, address, port, kind, key):
        s = {"api_key": "OLDKEY", "ts_address": "10.0.0.5", "webquery_port": 10443, "webquery_https": True,
             "webquery_fingerprint": self.FP, "server_id": 1}
        page = FakePage(s)
        raw = {"part": ["ts_server"], "password": ["pw"], "address": [address], "port": [str(port)], "kind": [kind],
               "fingerprint": [self.FP], "api_key": [key]}
        probes = []

        class Probe:
            def __init__(self, ip, port, key, *rest):
                probes.append((ip, key))

            def check(self):
                return None

            def cmd(self, *a):
                return [{"virtualserver_name": "TS"}]

        with mock.patch.object(settings_page, "check_address", lambda a, https: (a, None)), \
                mock.patch.object(settings_page, "Query", Probe):
            text = settings_page.SettingsPages.store_settings(page, raw)
        return text, probes

    def test_other_server_without_key_is_refused(self):
        text, probes = self.save("10.0.0.9", 10443, "https", "")
        self.assertEqual(probes, [])

    def test_switch_to_unencrypted_without_key_is_refused(self):
        text, probes = self.save("10.0.0.5", 10443, "http", "")
        self.assertEqual(probes, [])

    def test_same_server_keeps_the_key(self):
        text, probes = self.save("10.0.0.5", 10443, "https", "")
        self.assertEqual(probes, [("10.0.0.5", "OLDKEY")])


class KeyOnlyToSafeAddresses(unittest.TestCase):
    """Review S9: API keys never go to link-local / cloud metadata, 0.x, multicast or addresses with user:password@."""

    def test_protected_addresses_are_refused(self):
        for url in ("https://169.254.169.254/latest/meta-data", "https://[fe80::1]/", "https://0.0.0.0/",
                    "https://0.1.2.3/", "https://224.0.0.1/", "https://100.100.100.200/", "https://168.63.129.16/",
                    "https://[fd00:ec2::254]/", "https://[::ffff:169.254.169.254]/", "https://[::169.254.169.254]/",
                    "https://[64:ff9b::a9fe:a9fe]/", "https://[2002:a9fe:a9fe::]/"):
            self.assertTrue(games.url_problem(url), msg=url)

    def test_wrong_form_is_refused(self):
        for url in ("http://panel.example.org", "https://user:pass@panel.example.org", "https://@10.0.0.5",
                    "https://", "https://panel.example.org:99999", "ftp://panel.example.org", ""):
            self.assertTrue(games.url_problem(url), msg=url)

    def test_lan_this_machine_and_public_addresses_stay_allowed(self):
        # This machine on purpose: panels often run there, and the certificate check protects anyway.
        for url in ("https://192.168.1.20/api", "https://10.0.0.5:8443", "https://172.18.0.3", "https://100.64.1.2",
                    "https://[fd00::1]/", "https://203.0.113.7/", "https://127.0.0.1/", "https://127.0.1.1/",
                    "https://[::1]/", "https://localhost:8443/"):
            self.assertEqual(games.url_problem(url), "", msg=url)

    def test_name_that_resolves_to_metadata_is_refused(self):
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]
        with mock.patch.object(games.socket, "getaddrinfo", return_value=answer):
            self.assertTrue(games.url_problem("https://panel.example.org"))

    def test_name_without_dns_answer_is_refused(self):
        with mock.patch.object(games.socket, "getaddrinfo", side_effect=socket.gaierror("no such name")):
            self.assertTrue(games.url_problem("https://panel.example.org"))

    def test_send_request_never_connects_to_a_protected_address(self):
        with mock.patch.object(games.socket, "create_connection") as connected:
            with self.assertRaises(games.SetupError):
                games.send_request("https://169.254.169.254/latest", "ptlc_SECRET")
            connected.assert_not_called()

    def test_connects_to_exactly_the_checked_ip(self):
        """No second DNS lookup that could answer differently (DNS rebinding)."""
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.7", 8443))]
        with mock.patch.object(games.socket, "getaddrinfo", return_value=answer) as looked_up, \
                mock.patch.object(games.socket, "create_connection", side_effect=OSError("stop")) as connected:
            with self.assertRaises(OSError):
                games.send_request("https://panel.example.org:8443/api/client", "ptlc_SECRET")
        self.assertEqual(looked_up.call_count, 1)
        self.assertEqual(connected.call_args[0][0], ("203.0.113.7", 8443))

    def test_panel_refuses_a_strange_server_id(self):
        panel = games.Panel("https://panel.example.org", "ptlc_SECRET")
        with mock.patch.object(games, "send_request") as sent:
            for sid in ("../../admin", "a/b", "x?y=1", "", "a" * 41):
                with self.assertRaises(games.SetupError, msg=sid):
                    panel.condition(sid)
                with self.assertRaises(games.SetupError, msg=sid):
                    panel.power(sid, "start")
            sent.assert_not_called()

    def test_panel_form_refuses_metadata_before_sending_the_key(self):
        with mock.patch.object(games, "send_request") as sent:
            p, error = game_servers.GamesPages.check_panel(
                mock.Mock(bot=mock.Mock(s={"panels": []})), "Cloud", "https://169.254.169.254", "ptlc_12345678")
        self.assertIsNone(p)
        self.assertTrue(error)
        sent.assert_not_called()


class PanelOverTLS(unittest.TestCase):
    """A real https server on this machine: the request, the certificate check and redirects."""

    @classmethod
    def setUpClass(cls):
        import http.server
        import ssl
        from hambot.certificate import generate_cert
        cert, key, _ = generate_cert("localhost", alt_names=("localhost",))
        folder = tempfile.mkdtemp(prefix="hambot-tls-")
        cls.cert = os.path.join(folder, "cert.pem")
        with open(cls.cert, "w") as f:
            f.write(cert)
        with open(os.path.join(folder, "key.pem"), "w") as f:
            f.write(key)
        seen = cls.seen = []
        answers = cls.answers = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("Host"), self.headers.get("Authorization")))
                status, body = answers.get(self.path.split("?")[0], (200, b'{"data": []}'))
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "https://other.example.org/steal")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.cert, os.path.join(folder, "key.pem"))
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def trusted(self):
        import ssl
        return mock.patch.object(games, "_tls", lambda: ssl.create_default_context(cafile=self.cert))

    def setUp(self):
        self.seen.clear()
        self.answers.clear()

    def test_request_reaches_the_panel_with_name_and_key(self):
        with self.trusted():
            answer = games.send_request(f"https://localhost:{self.port}/api/client?page=1", "ptlc_SECRET")
        self.assertEqual(answer, {"data": []})
        self.assertEqual(self.seen, [("/api/client?page=1", f"localhost:{self.port}", "Bearer ptlc_SECRET")])

    def test_unknown_certificate_is_refused(self):
        with self.assertRaises(OSError):
            games.send_request(f"https://localhost:{self.port}/api/client", "ptlc_SECRET")
        self.assertEqual(self.seen, [])

    def test_redirect_is_not_followed(self):
        self.answers["/api/client"] = (302, b"")
        with self.trusted(), self.assertRaises(OSError) as caught:
            games.send_request(f"https://localhost:{self.port}/api/client", "ptlc_SECRET")
        self.assertEqual(caught.exception.code, 302)
        self.assertEqual(len(self.seen), 1)

    def test_answer_that_is_no_object_is_refused(self):
        self.answers["/api/client"] = (200, b"[1, 2, 3]")
        with self.trusted(), self.assertRaises(ValueError):
            games.send_request(f"https://localhost:{self.port}/api/client", "ptlc_x")


class MusicBotSetup(unittest.TestCase):
    """Without a music bot only the setup card shows; admins never get the "an admin can" text."""

    def page(self, admin):
        from hambot.web.features import FeaturesPages

        class Page(FeaturesPages):
            path = "/music-bot"
            bot = mock.Mock(s={"music_bot": {"name": ""}, "afk": {}}, music=None)
            is_admin = staticmethod(lambda: admin)
            may = staticmethod(lambda p: admin)
            paths = staticmethod(lambda ch: {})
        return Page()

    def test_admin_without_connection_gets_no_viewer_text(self):
        html = self.page(True).music_bot_page(None)
        self.assertNotIn("An admin can set it up here.", html)
        self.assertIn("connected to the TS server", html)
        self.assertNotIn("same2", html)

    def test_viewer_gets_no_setup_steps(self):
        html = self.page(False).music_bot_page(None)
        self.assertIn("An admin can set it up here.", html)
        self.assertNotIn("rule num", html)


class MinecraftAnswers(unittest.TestCase):
    def serve(self, answer):
        """Local TCP server that sends `answer` to the first connection."""
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)

        def run():
            c, _ = srv.accept()
            c.recv(1024)
            try:
                c.sendall(answer)
                time.sleep(0.5)
            except OSError:
                pass
            c.close()
            srv.close()
        threading.Thread(target=run, daemon=True).start()
        return srv.getsockname()[1]

    def test_huge_announced_length_is_refused(self):
        port = self.serve(games.varint(100) + games.varint(0) + games.varint(2_000_000_000) + b"{")
        with self.assertRaises(ValueError):
            games.minecraft_status(f"127.0.0.1:{port}")

    def test_normal_answer(self):
        body = json.dumps({"players": {"online": 3, "max": 20}}).encode()
        port = self.serve(games.varint(len(body) + 3) + games.varint(0) + games.varint(len(body)) + body)
        self.assertEqual(games.minecraft_status(f"127.0.0.1:{port}"), (3, 20))

    def test_answer_that_is_no_object(self):
        body = b"[1, 2]"
        port = self.serve(games.varint(len(body) + 2) + games.varint(0) + games.varint(len(body)) + body)
        with self.assertRaises(ValueError):
            games.minecraft_status(f"127.0.0.1:{port}")

    def test_port_outside_the_range(self):
        for address in ("127.0.0.1:0", "127.0.0.1:70000", "127.0.0.1:x", ":25565"):
            with self.assertRaises(ValueError, msg=address):
                games.minecraft_status(address)


class SteamAnswers(unittest.TestCase):
    def serve(self, answer, from_other=None):
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))

        def run():
            data, addr = srv.recvfrom(1024)
            if from_other is not None:
                other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                other.sendto(from_other, addr)
                other.close()
                time.sleep(0.1)
            srv.sendto(answer, addr)
            srv.close()
        threading.Thread(target=run, daemon=True).start()
        return srv.getsockname()[1]

    @staticmethod
    def info(players, maximum):
        return b"\xFF\xFF\xFF\xFFI\x11" + b"Name\x00Map\x00dir\x00Game\x00" + b"\x00\x00" + bytes([players, maximum])

    def test_truncated_answer(self):
        port = self.serve(b"\xFF\xFF\xFF\xFFI\x11Name\x00Map\x00dir\x00Game\x00\x00")
        with self.assertRaises(ValueError):
            games.steam_status(f"127.0.0.1:{port}")

    def test_forged_answer_from_another_address_is_ignored(self):
        port = self.serve(self.info(2, 10), from_other=self.info(99, 99))
        self.assertEqual(games.steam_status(f"127.0.0.1:{port}"), (2, 10))

    def test_address_without_port(self):
        with self.assertRaises(ValueError):
            games.steam_status("127.0.0.1")


class FriendCantAssignAdminGroups(unittest.TestCase):
    """The bot assigns groups as serveradmin: a friend account must not hand out groups that can change the server."""

    def test_which_groups_count_as_admin(self):
        from hambot.permissions import grants_admin
        self.assertFalse(grants_admin({"i_group_member_add_power": {"permvalue": "25"}}))
        self.assertTrue(grants_admin({"i_group_member_add_power": {"permvalue": "75"}}))
        self.assertTrue(grants_admin({"i_permission_modify_power": {"permvalue": "1"}}))
        self.assertTrue(grants_admin({"b_virtualserver_modify_name": {"permvalue": "1"}}))
        self.assertFalse(grants_admin({"b_virtualserver_modify_name": {"permvalue": "0"}}))

    def bot(self, perms_by_sgid, failing=()):
        from hambot.bot import Bot
        from hambot.query import QueryError
        b = mock.Mock()
        b.admin_groups, b.admin_groups_checked = None, (0, ())

        def cmd(name, args=None, flags=()):
            if args["sgid"] in failing:
                raise QueryError(1, "no")
            return [{"permsid": k, "permvalue": v} for k, v in perms_by_sgid[args["sgid"]].items()]
        b.q.cmd = cmd
        items = [{"sgid": s, "type": "1"} for s in list(perms_by_sgid) + list(failing)]
        Bot.check_admin_groups(b, items)
        return lambda sgid: Bot.may_assign(b, sgid)

    def test_admin_group_and_unchecked_group_are_refused(self):
        may = self.bot({"6": {"i_permission_modify_power": "75"}, "7": {"i_group_member_add_power": "10"}},
                       failing=("8",))
        self.assertFalse(may("6"))
        self.assertTrue(may("7"))
        self.assertFalse(may("8"))    # couldn't be checked: safe side
        self.assertFalse(may("99"))   # unknown group

    def test_group_locked_for_friend_but_not_for_admin(self):
        from hambot.web.security import SecurityPages
        page = mock.Mock()
        page.rank_icons.return_value = {}
        page.bot.bait_sgid.return_value = None
        page.bot.s = {"security": {}}
        page.bot.may_assign = lambda sgid: sgid == "7"
        page.is_admin.return_value = False
        self.assertTrue(SecurityPages.group_locked(page, 6))
        self.assertEqual(SecurityPages.group_locked(page, 7), "")
        page.is_admin.return_value = True
        self.assertEqual(SecurityPages.group_locked(page, 6), "")


class CountingFailedAttempts(unittest.TestCase):
    def test_parallel_attempts_get_exactly_the_limit(self):
        from hambot.web.accounts import reserve_attempt
        table, now, results = {}, time.time(), []
        start = threading.Barrier(40)

        def attempt():
            start.wait()
            results.append(reserve_attempt(table, {"1.2.3.4": 5, "account:admin": 10}, now))
        threads = [threading.Thread(target=attempt) for _ in range(40)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count(None), 5)
        self.assertEqual(len(table["1.2.3.4"]), 5)   # a locked key gets nothing added

    def test_full_table_keeps_the_locked_keys(self):
        from hambot.web import accounts
        now = time.time()
        table = {"locked": [now] * 5}
        with mock.patch.object(accounts, "ATTEMPT_KEYS_MAX", 50):
            for i in range(200):
                accounts.reserve_attempt(table, {f"10.0.{i}.1": 5}, now)
            self.assertLessEqual(len(table), 51)
            self.assertIsNotNone(accounts.reserve_attempt(table, {"locked": 5}, now))

    def test_security_page_tells_addresses_and_accounts_apart(self):
        from hambot.web import accounts
        from hambot.web.security import SecurityPages
        now = time.time()
        with mock.patch.dict(accounts.FAILED_ATTEMPTS, {"10.0.0.1": [now] * 2, "account:nora": [now] * 2,
                                                        "confirm:admin": [now]}, clear=True):
            kinds = sorted((kind, who) for kind, who, _, _ in SecurityPages.failed_attempts(mock.Mock()))
        self.assertEqual(kinds, [("account", "admin"), ("account", "nora"), ("address", "10.0.0.1")])

    def test_ipv6_counts_per_network(self):
        from hambot.web.accounts import address_key
        self.assertEqual(address_key("2001:db8:1:2::5"), address_key("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(address_key("2001:db8:1:2::5"), address_key("2001:db8:1:3::5"))
        self.assertEqual(address_key("::ffff:10.0.0.1"), "10.0.0.1")


class OneTimeCodes(unittest.TestCase):
    def setUp(self):
        from hambot.web import accounts
        self.a = accounts
        try:
            os.remove(accounts.code_file())
        except OSError:
            pass

    def test_codes_of_two_accounts_both_stay_valid(self):
        c1 = self.a.generate_one_time_code("admin", "reset", 10)
        c2 = self.a.generate_one_time_code("Nora", "reset", 10)
        self.assertTrue(self.a.redeem_one_time_code("admin", c1)[0])
        self.assertTrue(self.a.redeem_one_time_code("nora", c2)[0])
        self.assertIsNone(self.a.one_time_code_open("admin"))

    def test_code_works_only_once_also_in_parallel(self):
        code = self.a.generate_one_time_code("admin", "reset", 10)
        results = []
        start = threading.Barrier(10)

        def redeem():
            start.wait()
            results.append(self.a.redeem_one_time_code("admin", code)[0])
        threads = [threading.Thread(target=redeem) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count(True), 1)

    def test_code_file_of_an_older_version_still_works(self):
        code = "7K4P-M2QX-9TRB"
        with open(self.a.code_file(), "w", encoding="utf-8") as f:
            json.dump({"name": "admin", "purpose": "reset", "hash": self.a._code_hash(code),
                       "until": time.time() + 600, "error": 0}, f)
        self.assertFalse(self.a.redeem_one_time_code("other", code)[0])
        self.assertTrue(self.a.redeem_one_time_code("admin", code)[0])


class DeletedAccount(unittest.TestCase):
    def test_sessions_end_when_the_account_is_deleted(self):
        from hambot.web.accounts import SESSIONS
        s = {"website": {"accounts": [{"name": "admin", "admin": True}, {"name": "Nora", "snapshot": 1}]}}
        page = FakePage(s)
        page.find_account = lambda n: next((a for a in s["website"]["accounts"] if a["name"].lower() == n.lower()), None)
        page.accounts = lambda: s["website"]["accounts"]
        SESSIONS["t-nora"] = {"name": "Nora", "until": time.time() + 60}
        SESSIONS["t-admin"] = {"name": "admin", "until": time.time() + 60}
        settings_page.SettingsPages.change_accounts(page, {"op": ["delete"], "name": ["nora"]}, {})
        self.assertNotIn("t-nora", SESSIONS)
        self.assertIn("t-admin", SESSIONS)

    def test_new_account_with_the_same_name_gets_another_snapshot(self):
        s = {"website": {"accounts": [{"name": "admin", "admin": True}]}}
        page = FakePage(s)
        page.find_account = lambda n: None
        page.accounts = lambda: s["website"]["accounts"]
        settings_page.SettingsPages.change_accounts(page, {"op": ["create"], "name": ["Nora"]}, {})
        self.assertNotEqual(s["website"]["accounts"][1]["snapshot"], 1)   # old sessions had snapshot 1 at most


class TrapLog(unittest.TestCase):
    def test_nickname_cant_put_another_id_in_front(self):
        from hambot.trap import ASSIGNMENT
        line = ("client 'Victim'(id:5) was added to servergroup 'Bait'(id:30) by client "
                "'x'(id:42) by client 'y'(id:7)")
        m = ASSIGNMENT.search(line)
        self.assertEqual((m.group(1), m.group(2), m.group(3)), ("5", "30", "7"))


class FormsOnlyFromThisPage(unittest.TestCase):
    def check(self, headers, https=True):
        from hambot.web.server import Website
        page = mock.Mock()
        page.headers, page.https = headers, https
        return Website.same_origin(page)

    def test_origins(self):
        self.assertTrue(self.check({"Origin": "https://bot.example.org", "Host": "bot.example.org:443"}))
        self.assertTrue(self.check({"Origin": "https://bot.example.org:8443", "Host": "bot.example.org:8443"}))
        self.assertFalse(self.check({"Origin": "https://bot.example.org:9999", "Host": "bot.example.org:8443"}))
        self.assertFalse(self.check({"Origin": "http://bot.example.org:8443", "Host": "bot.example.org:8443"}))
        self.assertFalse(self.check({"Origin": "https://evil.example.org", "Host": "bot.example.org"}))
        self.assertFalse(self.check({"Origin": "https://bot.example.org", "Host": "bot.example.org",
                                     "Sec-Fetch-Site": "same-site"}))
        self.assertFalse(self.check({"Host": "bot.example.org"}))


class WebsiteCertificate(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(dir=DATA)
        self.settings = {"website": {"https": True, "address": "https://bot.example.org:8443"}}

    def test_new_certificate_carries_the_address_not_the_bot(self):
        import ssl
        from hambot.web import server
        with mock.patch.object(server, "DATA_FOLDER", self.folder):
            context, fp = server.https_kontext(self.settings)
        path = os.path.join(self.folder, "web_cert.pem")
        info = ssl._ssl._test_decode_cert(path)
        self.assertEqual(info["subject"], ((("commonName", "bot.example.org"),),))
        self.assertIn(("DNS", "bot.example.org"), info["subjectAltName"])
        self.assertIn(("DNS", "localhost"), info["subjectAltName"])
        days = (ssl.cert_time_to_seconds(info["notAfter"]) - time.time()) / 86400
        self.assertLess(days, 400)
        self.assertFalse(server.cert_needs_renewal(path))   # fresh and own: stays

    def write(self, text):
        path = os.path.join(self.folder, "web_cert.pem")
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_old_own_certificate_gets_renewed_foreign_one_never(self):
        from hambot import certificate
        from hambot.web.server import cert_needs_renewal
        old, _, _ = certificate.generate_cert(name="TS Verwaltung", days=3650)   # as before 1.0.2: no SAN
        self.assertTrue(cert_needs_renewal(self.write(old)))
        other, _, _ = certificate.generate_cert(name="Someone else", days=3650)  # put there by the admin
        self.assertFalse(cert_needs_renewal(self.write(other)))
        short, _, fp = certificate.generate_cert(name="bot.example.org", days=10, alt_names=("bot.example.org",))
        path = self.write(short)
        self.assertFalse(cert_needs_renewal(path))                # not marked as ours: never touched
        with open(os.path.join(self.folder, "web_cert.own"), "w") as f:
            f.write(fp + "\n")
        self.assertTrue(cert_needs_renewal(path))                 # ours and runs out soon


class NoSoftwareName(unittest.TestCase):
    def test_answers_have_no_server_header(self):
        from hambot.web.server import Website
        page = mock.Mock()
        page.request_version = "HTTP/1.1"
        page._headers_buffer = []
        Website.send_response(page, 200)
        page.send_header.assert_called_once()
        self.assertEqual(page.send_header.call_args[0][0], "Date")


class Passwords(unittest.TestCase):
    def test_rules_for_new_passwords(self):
        from hambot.web.accounts import password_problem
        for bad in ("short", "x" * 257, "Passwort2024!", "!!qwertz12345", "123456789012", "nora-is-great-1",
                    "aaaaaaaaaaaaaa", "abababababab"):
            self.assertTrue(password_problem(bad, "Nora"), bad)
        self.assertEqual(password_problem("the cat sleeps on my keyboard", "Nora"), "")

    def test_old_hash_is_renewed_at_sign_in(self):
        import base64
        import hashlib
        from hambot.web import accounts
        from hambot.web.server import Website
        salt = b"0123456789abcdef"
        value = hashlib.pbkdf2_hmac("sha256", b"old but fine 1", salt, 300000)
        old = f"pbkdf2_sha256$300000${base64.b64encode(salt).decode()}${base64.b64encode(value).decode()}"
        account = {"name": "Nora", "hash": old, "snapshot": 1}
        page = mock.Mock()
        page.bot.s = {"website": {"accounts": [account]}}
        page.find_account = lambda n: account if n.lower() == "nora" else None
        self.assertIs(Website.check_login(page, "Nora", "old but fine 1"), account)
        self.assertTrue(account["hash"].startswith(f"pbkdf2_sha256${accounts.HASH_CYCLES}$"))
        self.assertTrue(accounts.check_password("old but fine 1", account["hash"]))
        self.assertIsNone(Website.check_login(page, "Nora", "wrong"))


class AnswersOfOtherServices(unittest.TestCase):
    class Answer:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, size=-1):
            return self.body

    def test_github_answer_that_is_no_object(self):
        from hambot import update
        with mock.patch.object(update.urllib.request, "urlopen", lambda *a, **k: self.Answer(b"[1]")):
            state = update.look_up("someone/something")
        self.assertTrue(state["error"])

    def test_twitch_answer_that_is_no_object(self):
        from hambot import twitch
        with mock.patch.object(twitch.urllib.request, "urlopen", lambda *a, **k: self.Answer(b"[1]")):
            with self.assertRaises(ValueError):
                twitch.Twitch()._request("https://api.twitch.tv/helix/streams")

    def test_unencrypted_ts_connection_only_into_the_own_network(self):
        from hambot.query import own_network_addresses
        self.assertIn("127.0.0.1", own_network_addresses("127.0.0.1"))
        with self.assertRaises(ValueError):
            own_network_addresses("8.8.8.8")


class NamesFromVisitors(unittest.TestCase):
    def test_action_uses_the_nickname_of_the_ts_server(self):
        from hambot.web.server import Website
        page = mock.Mock()
        page.bot.snapshot = {"clients": [{"clid": "5", "client_database_id": "9", "client_nickname": "Nora"}]}
        page.bot.groups_state = {"members": {"7": [{"cldbid": "12", "client_nickname": "Chris"}]}}
        self.assertEqual(Website.real_name(page, {"clid": "5", "cldbid": ""}), "Nora")
        self.assertEqual(Website.real_name(page, {"clid": "", "cldbid": "12"}), "Chris")
        self.assertEqual(Website.real_name(page, {"clid": "", "cldbid": "99"}), "#99")

    def test_control_characters_are_removed(self):
        from hambot.web.accounts import printable
        self.assertEqual(printable("admin\n12:00  Website: fake line"), "admin12:00  Website: fake line")
        self.assertEqual(printable("\r\n", "(empty)"), "(empty)")

    def test_nickname_with_bbcode_in_the_welcome_message(self):
        from hambot.bot import Bot
        b = mock.Mock()
        b.is_known = {"1"}
        b.s = {"welcome": {"text": "Hi {name}!"}}
        b.is_bot = lambda c: False
        Bot.greet(b, [{"clid": "1"}, {"clid": "2", "client_nickname": "[url=https://evil.example]x[/url]"}])
        text = b.message.call_args[0][1]
        self.assertNotIn("[", text)
        self.assertNotIn("]", text)

    def test_icon_type_from_its_content(self):
        from hambot.icons import image_type
        self.assertEqual(image_type(b"\xff\xd8\xff\xe0rest"), "image/jpeg")
        self.assertEqual(image_type(b"GIF89a..."), "image/gif")
        self.assertEqual(image_type(b"\x89PNG\r\n\x1a\n..."), "image/png")


class Translations(unittest.TestCase):
    def test_placeholders_may_be_called_like_the_parameters(self):
        from hambot.i18n import tr, tr_bot, tr_in
        self.assertEqual(tr_bot("Trap: {text}", text="x"), "Trap: x")
        self.assertEqual(tr("“{text}”", text="y"), "“y”")
        self.assertEqual(tr_in("en", "{code} {text}", code=1, text=2), "1 2")

    def test_numbers_by_language(self):
        from hambot import i18n
        from hambot.web.layout import number
        with mock.patch.object(i18n, "current", return_value="en"):
            self.assertEqual((number(1000), number(2.5)), ("1,000", "2.5"))
        with mock.patch.object(i18n, "current", return_value="de"):
            self.assertEqual((number(1000), number(2.5), number(1500.5)), ("1.000", "2,5", "1.500,5"))


class TrapIgnoresNames(unittest.TestCase):
    def test_looking_like_the_music_bot_doesnt_help(self):
        import inspect
        from hambot import trap
        # The trap must decide by groups only, never by a nickname anyone can choose.
        self.assertNotIn("is_music_bot(", inspect.getsource(trap).replace("Not is_music_bot", ""))


class Egg(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "install", "pterodactyl", "egg-ts6hambot.json"), encoding="utf-8") as f:
            self.egg = json.load(f)

    def test_egg_waits_for_the_start_text(self):
        # Without this text the panel shows the server as “Starting” forever.
        done = json.loads(self.egg["config"]["startup"])["done"]
        with open(os.path.join(ROOT, "hambot", "startup.py"), encoding="utf-8") as f:
            self.assertIn(f'log("{done}.")', f.read())

    def test_auto_update_off_by_default(self):
        variable = next(v for v in self.egg["variables"] if v["env_variable"] == "AUTO_UPDATE")
        self.assertEqual(variable["default_value"], "0")


class Appearance(unittest.TestCase):
    def setUp(self):
        from hambot.web.colors import ColorPages
        self.site = ColorPages()
        self.site.account = {"name": "nora"}
        self.site.bot = mock.Mock(s={"website": {"accounts": [self.site.account]}})
        self.site.is_admin = lambda: False

    def test_only_known_themes_are_saved(self):
        self.site.change_color({"theme": "neon"})
        self.assertNotIn("theme", self.site.account)
        self.site.change_color({"theme": "light"})
        self.assertEqual(self.site.theme(), "light")
        self.site.change_color({"theme": ""})   # System: follows the device
        self.assertNotIn("theme", self.site.account)

    def test_switch_in_the_head_keeps_the_color(self):
        self.site.account["color"] = "pink"
        self.assertEqual(self.site.change_color({"op": "theme", "theme": "dark"}), "")
        self.assertEqual((self.site.theme(), self.site.account["color"]), ("dark", "pink"))
        self.site.change_color({"op": "theme", "theme": ""})   # only light or dark here
        self.assertEqual(self.site.theme(), "dark")

    def test_theme_becomes_a_class_on_the_page(self):
        from hambot.web.layout import page
        self.assertIn("t-dark'", page("x", "", theme="dark"))
        self.assertIn("t-auto'", page("x", "", theme="<script>"))
        self.assertIn("t-auto'", page("x", ""))


class Changelog(unittest.TestCase):
    def setUp(self):
        from hambot.web.changelog_page import ChangelogPages
        self.site = ChangelogPages()
        self.site.account = {"name": "nora"}
        self.site.bot = mock.Mock(s={"website": {"accounts": [self.site.account]}})

    def test_text_from_the_file_is_escaped(self):
        from hambot import changelog
        v = changelog.parse("## 9.0.0 (Beta) · 2030-01-01\n### New\n- <script>x</script> and `code` and **bold**\n"
                            "  goes on here\n- second\n## 8.0.0\n### Empty\n")
        self.assertEqual(len(v), 1)   # a version without entries is left out
        self.assertEqual((v[0]["version"], v[0]["date"]), ("9.0.0 (Beta)", "2030-01-01"))
        entry = v[0]["sections"][0][1][0]
        self.assertNotIn("<script>", entry)
        self.assertIn("&lt;script&gt;", entry)
        self.assertIn("<code>code</code>", entry)
        self.assertIn("<b>bold</b>", entry)
        self.assertTrue(entry.endswith("goes on here"))

    def test_only_plain_https_links(self):
        from hambot.changelog import inline
        self.assertEqual(inline("[Panda](https://github.com/x/panda)"),
                         "<a href='https://github.com/x/panda' target=_blank rel='noopener noreferrer'>Panda</a>")
        for bad in ("[x](javascript:alert(1))", "[x](http://example.org)", "[x](https://a.b/'onmouseover='y)",
                    "[x](https://a.b/\" onclick=\"y)"):
            self.assertNotIn("<a ", inline(bad), bad)

    def test_the_running_version_is_in_the_changelog(self):
        from hambot import changelog
        for code in ("en", "de"):
            versions = changelog.entries(code)
            self.assertTrue(versions and changelog.is_current(versions[0]["version"]), code)
        self.assertTrue(changelog.file_for("../../etc").endswith("CHANGELOG.md"))   # never a path from outside

    def test_chip_until_opened(self):
        self.assertIn("new-chip", self.site.version_line())
        self.site.changelog_seen()
        self.assertNotIn("new-chip", self.site.version_line())
        self.assertIn("data-changelog", self.site.version_line())
        dialog = self.site.changelog_dialog()
        self.assertIn("<dialog class=changelog id=changelog", dialog)
        self.assertNotIn(" style=", dialog)

    def test_new_accounts_have_seen_it(self):
        from hambot.common import VERSION
        site = settings_page.SettingsPages()
        site.bot = mock.Mock(s={"website": {"accounts": []}})
        site.accounts = lambda: site.bot.s["website"]["accounts"]
        site.find_account = lambda name: None
        site.is_admin = lambda: True
        site.account = {"name": "admin", "admin": True}
        site.change_accounts({"op": ["create"], "name": ["nora"]}, {})
        created = site.bot.s["website"]["accounts"]
        self.assertEqual([a.get("seen_version") for a in created], [VERSION])


class VersionEverywhere(unittest.TestCase):
    def test_readme_badge_and_changelog_name_the_running_version(self):
        # Forgotten once: README badge stayed on 1.0.1 after the release of 1.1.0. tools/demo.py writes the badge.
        from hambot.common import VERSION
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        short = re.sub(r"\s+", " ", re.sub(r"[()]", "", VERSION)).strip().lower()   # 1.1.0 (Beta) -> 1.1.0 beta
        for name in ("README.md", "README.de.md"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                self.assertIn(f"[![Version {short}]", f.read(), name)
        with open(os.path.join(root, "docs", "badges", "version.svg"), encoding="utf-8") as f:
            self.assertIn(f">{short}</text>", f.read())
        for name in ("CHANGELOG.md", "CHANGELOG.de.md"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                self.assertIn(f"\n## {VERSION} · ", f.read(), name)


class RoomOwnerGroup(unittest.TestCase):
    def test_found_in_any_language(self):
        from hambot import i18n
        from hambot.permissions import OWNER_GROUP
        # Created in the bot's language; a bot switched to another language still finds the old group.
        self.assertEqual(OWNER_GROUP, "Room owner")
        self.assertIn("Raum-Besitzer", i18n.all_translations(OWNER_GROUP))


if __name__ == "__main__":
    unittest.main()
