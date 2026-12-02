"""
Security tests: safe saving of the settings, API keys that stay with their address, answers of game servers.
Standard library only:

    python -m unittest discover -s tests -v
"""
import json
import os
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
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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


if __name__ == "__main__":
    unittest.main()
