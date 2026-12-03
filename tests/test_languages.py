"""Language files: grouped layout, guide for translators, placeholder check."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from hambot import i18n  # noqa: E402
import languages  # noqa: E402


class LanguageFiles(unittest.TestCase):
    def test_german_file_is_up_to_date_and_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(ROOT, "languages", "de.json"), encoding="utf-8") as f:
                committed = f.read()
            with open(os.path.join(folder, "de.json"), "w", encoding="utf-8", newline="\n") as f:
                f.write(committed)
            missing, broken = languages.sync("de", folder, quiet=True)
            with open(os.path.join(folder, "de.json"), encoding="utf-8") as f:
                self.assertEqual(f.read(), committed, "run python tools/languages.py")
        self.assertEqual((missing, broken), ([], []))

    def test_layout_has_guide_and_groups_in_menu_order(self):
        with open(os.path.join(ROOT, "languages", "de.json"), encoding="utf-8") as f:
            data = json.load(f)
        keys = list(data)
        self.assertEqual(keys[:2], ["_name", "_how_to"])
        self.assertTrue(any("{curly braces}" in line for line in data["_how_to"]))
        names = [name for name, _about, _files in languages.GROUPS]
        self.assertEqual([k for k in keys[2:] if k in names], [k for k in names if k in keys])
        self.assertNotIn(languages.OTHER, keys, "add the new file to GROUPS in tools/languages.py")
        for group in keys[2:]:
            self.assertTrue(data[group]["_about"])

    def test_new_language_is_a_template(self):
        with tempfile.TemporaryDirectory() as folder:
            missing, broken = languages.sync("fr", folder, quiet=True)
            with open(os.path.join(folder, "fr.json"), encoding="utf-8") as f:
                data = json.load(f)
        self.assertEqual(data["_name"], "fr")
        self.assertEqual(len(missing), sum(len(texts) for _n, _a, texts in languages.grouped()))
        self.assertEqual(broken, [])

    def test_sync_keeps_translations_from_old_flat_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "fr.json"), "w", encoding="utf-8") as f:
                json.dump({"_name": "Français", "Language": "Langue", "Not used any more": "x"}, f)
            languages.sync("fr", folder, quiet=True)
            with open(os.path.join(folder, "fr.json"), encoding="utf-8") as f:
                flat = i18n.flatten(json.load(f))
        self.assertEqual(flat["_name"], "Français")
        self.assertEqual(flat["Language"], "Langue")
        self.assertNotIn("Not used any more", flat)

    def test_refuses_odd_language_codes(self):
        for code in ("en", "../x", "french"):
            run = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "languages.py"), code],
                                 capture_output=True, text=True, cwd=ROOT)
            self.assertNotEqual(run.returncode, 0, code)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "x.json")))


class Loading(unittest.TestCase):
    def load(self, files):
        with tempfile.TemporaryDirectory() as folder:
            for name, data in files.items():
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    json.dump(data, f)
            with mock.patch.object(i18n, "FOLDER", folder), mock.patch("builtins.print") as said:
                i18n.load()
        self.addCleanup(i18n.load)
        return said

    def test_grouped_and_flat_files(self):
        self.load({"fr.json": {"_name": "Français", "_how_to": ["…"],
                               "Menu": {"_about": "Side menu", "Language": "Langue"}},
                   "it.json": {"_name": "Italiano", "Language": "Lingua"}})
        self.assertEqual(i18n.tr_in("fr", "Language"), "Langue")
        self.assertEqual(i18n.tr_in("it", "Language"), "Lingua")
        self.assertEqual(i18n.languages()["fr"], "Français")
        self.assertNotIn("_about", i18n._texts["fr"])
        self.assertNotIn("_how_to", i18n._texts["fr"])

    def test_translation_without_its_placeholders_shows_english(self):
        said = self.load({"fr.json": {"_name": "Français", "Menu": {
            "Hello {name}": "Bonjour {nom}",
            "Welcome <b>{name}</b>": "Bienvenue {name}",
            "{count} people, {name}": "{name}, {count} personnes"}}})
        self.assertEqual(i18n.tr_in("fr", "Hello {name}", name="Kim"), "Hello Kim")
        self.assertEqual(i18n.tr_in("fr", "Welcome <b>{name}</b>", name="Kim"), "Welcome <b>Kim</b>")
        self.assertEqual(i18n.tr_in("fr", "{count} people, {name}", count=3, name="Kim"), "Kim, 3 personnes")
        self.assertIn("2 texts shown in English", str(said.call_args))

    def test_fits(self):
        self.assertTrue(i18n.fits("Turn on {name}", "{name} einschalten"))
        self.assertFalse(i18n.fits("Turn on {name}", "Einschalten"))
        self.assertFalse(i18n.fits("<b>{a}</b> b", "{a} b"))
        self.assertTrue(i18n.fits("no placeholder", "kein Platzhalter"))  # release-check: ok


if __name__ == "__main__":
    unittest.main()
