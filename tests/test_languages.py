"""Language files: JSON grouped by page, translations in one column, short guide on top, placeholder check."""

import json
import os
import re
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

GERMAN = os.path.join(ROOT, "languages", "de.json")


def write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        return f.read()


class LanguageFiles(unittest.TestCase):
    def test_german_file_is_up_to_date_and_complete(self):
        with open(GERMAN, encoding="utf-8") as f:
            committed = f.read()
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "de.json", committed)
            missing, broken = languages.sync("de", folder, quiet=True)
            self.assertEqual(read(folder, "de.json"), committed, "run python tools/languages.py")
        self.assertEqual((missing, broken), ([], []))

    def test_template_is_up_to_date_and_empty(self):
        path = os.path.join(ROOT, "languages", "template.json")
        with open(path, encoding="utf-8") as f:
            committed = f.read()
        with tempfile.TemporaryDirectory() as folder:
            languages.template(folder)
            self.assertEqual(read(folder, "template.json"), committed, "run python tools/languages.py")
        data = json.loads(committed)
        self.assertIn("Rename this file", data["_how_to"][0])
        self.assertEqual(i18n.read_file(path), {})  # every quote empty, the name too
        texts = [t for name, group in data.items() if not name.startswith("_") for t in group]
        self.assertEqual(len(texts), sum(len(t) for _n, t in languages.grouped()))
        self.assertNotIn("template", i18n.files())

    def test_layout_guide_groups_and_one_column(self):
        with open(GERMAN, encoding="utf-8") as f:
            source = f.read()
        data = json.loads(source)
        self.assertEqual(list(data)[:2], ["_name", "_how_to"])
        self.assertEqual(list(data)[2:], [name for name, _files in languages.GROUPS])
        self.assertIn('    "Save":'.ljust(languages.COLUMN) + '"Speichern",', source.splitlines())
        lines = source.splitlines()
        start = lines.index('  "Menu, page frame and sign-in": {')
        for number, line in enumerate(lines[start:], start):
            if (line.startswith('  "') or line in ("", "  },", "  }", "}")
                    or line.startswith(" " * languages.COLUMN + '"')):
                continue  # heading, empty line, end of a group, translation of a long text (checked below)
            if line.endswith('":'):  # a long English text standing alone, the translation follows
                self.assertTrue(lines[number + 1].startswith(" " * languages.COLUMN + '"'), line)
                continue
            m = re.match(r'^ {4}".*?(?<!\\)": +"', line)  # the English text ends at the first quote without \
            self.assertTrue(m, line)
            self.assertEqual(m.end() - 1, languages.COLUMN, line)

    def test_long_text_on_its_own_line(self):
        long = "This page runs without https. Passwords travel unencrypted. The bot's console says what is wrong."
        self.assertEqual(languages.entry(long, "Ohne https."),
                         f'    "{long}":\n' + " " * languages.COLUMN + '"Ohne https.",')
        self.assertEqual(languages.entry("Save", "", last=True), '    "Save":'.ljust(languages.COLUMN) + '""')

    def test_new_language_is_a_template(self):
        with tempfile.TemporaryDirectory() as folder:
            missing, broken = languages.sync("fr", folder, quiet=True)
            texts = i18n.read_file(os.path.join(folder, "fr.json"))
            self.assertIn("python tools/languages.py fr", read(folder, "fr.json"))
        self.assertEqual(texts, {"_name": "fr"})
        self.assertEqual(len(missing), sum(len(t) for _n, t in languages.grouped()))
        self.assertEqual(broken, [])

    def test_old_flat_file_is_sorted_in(self):
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "fr.json", json.dumps({"_name": "Français", "Save": "Enregistrer", "Not used any more": "x"}))
            languages.sync("fr", folder, quiet=True)
            texts = i18n.read_file(os.path.join(folder, "fr.json"))
        self.assertEqual(texts, {"_name": "Français", "Save": "Enregistrer"})

    def test_broken_file_is_not_rewritten(self):
        broken = '{\n  "_name": "Français",\n  "Save": "Enregistrer"\n  "Cancel": "Annuler"\n}\n'
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "fr.json", broken)
            with mock.patch("builtins.print") as said:
                _missing, problems = languages.sync("fr", folder)
            self.assertEqual(read(folder, "fr.json"), broken)
        self.assertEqual(len(problems), 1)
        self.assertIn("line 4", str(said.call_args_list))

    def test_every_text_survives_writing_and_reading(self):
        groups = languages.grouped()
        old = {t: "x" + t for _n, texts in groups for t in texts}
        with tempfile.TemporaryDirectory() as folder:
            languages.write(os.path.join(folder, "xx.json"), "xx", "X", groups, old)
            texts = i18n.read_file(os.path.join(folder, "xx.json"))
        self.assertEqual(texts, {"_name": "X", **old})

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
                write(folder, name, data if isinstance(data, str) else json.dumps(data))
            with mock.patch.object(i18n, "FOLDER", folder), mock.patch("builtins.print") as said:
                i18n.load()
        self.addCleanup(i18n.load)
        return said

    def test_grouped_and_flat_files(self):
        self.load({"fr.json": {"_name": "Français", "_how_to": ["…"], "Menu": {"Language": "Langue"}},
                   "it.json": {"_name": "Italiano", "Language": "Lingua"}})
        self.assertEqual(i18n.tr_in("fr", "Language"), "Langue")
        self.assertEqual(i18n.tr_in("it", "Language"), "Lingua")
        self.assertEqual(i18n.languages(), {"en": "English", "fr": "Français", "it": "Italiano"})
        self.assertNotIn("_how_to", i18n._texts["fr"])

    def test_broken_file_is_skipped_with_its_line(self):
        said = self.load({"fr.json": '{"_name": "Français",\n "Save": "Enregistrer"\n "Cancel": "Annuler"}'})
        self.assertNotIn("fr", i18n.languages())
        self.assertIn("line 3", str(said.call_args))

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

    def test_fields_of_its_own_are_refused(self):
        # A translation must not read attributes or keys of a value (e.g. the panel key behind an error) or build huge
        # texts with a format of its own; broken braces would end in an error on the page.
        english = "{who} can't be used: {error}"
        for translated in ("{who}: {error.__traceback__.tb_frame.f_locals[panel]} {error}",
                           "{who}: {error} {error[0]}", "{who}: {error:>300000000}", "{who}: {error!r}",
                           "{who}: {0} {error}", "{who}: {error}}", "{who} {error} {", "{who}: {error} {who}"):
            self.assertFalse(i18n.fits(english, translated), translated)
        self.assertTrue(i18n.fits("Progress {done:.0f}%", "Fortschritt {done:.0f} %"))  # release-check: ok
        self.assertFalse(i18n.fits("Progress {done:.0f}%", "Fortschritt {done} %"))  # release-check: ok

    def test_no_markup_of_its_own(self):
        # Outside the English tags no < > " ' that could open a tag, comment out the page or end an attribute
        for translated in ("Anmelden <!-- ", "Anmelden <meta http-equiv=refresh content=0;url=https://x.example ",
                           "Anmelden' hidden x='", 'Anmelden" hidden x="', "Anmelden >"):
            self.assertFalse(i18n.fits("Sign in", translated), translated)
        self.assertTrue(i18n.fits('Script answers {"running": true}', 'Skript antwortet {"running": true}'))
        self.assertTrue(i18n.fits("<a href='/x'>Open</a>", "<a href='/x'>Öffnen</a>"))  # release-check: ok

    def test_straight_apostrophe_becomes_typographic(self):
        self.assertEqual(i18n.tidy("Delete access", "Supprimer l'accès"), "Supprimer l’accès")
        self.assertEqual(i18n.tidy("<a href='/x'>Open</a>", "<a href='/x'>L'ouvrir</a>"), "<a href='/x'>L’ouvrir</a>")
        self.assertEqual(i18n.tidy("Lea's room", "Jonas' Raum"), "Jonas' Raum")  # the English has one too
        self.load({"fr.json": {"_name": "Français", "Menu": {"Delete access": "Supprimer l'accès"}}})
        self.assertEqual(i18n.tr_in("fr", "Delete access"), "Supprimer l’accès")

    def test_translation_that_fails_while_filling_in_shows_english(self):
        self.load({"fr.json": {"_name": "Français", "Menu": {"Hello {name}": "Bonjour {name}"}}})
        i18n._texts["fr"]["Hello {name}"] = "Bonjour {name.x}"  # as if it had slipped through the check
        self.assertEqual(i18n.tr_in("fr", "Hello {name}", name="Kim"), "Hello Kim")

    def test_too_big_or_too_deep_file_is_skipped(self):
        deep = '{"_name": "Français", "Menu": ' + "[" * 100000 + "]" * 100000 + "}"
        said = self.load({"fr.json": deep, "it.json": '{"_name": "Italiano", "x": "' + "y" * i18n.MAX_BYTES + '"}'})
        self.assertNotIn("fr", i18n.languages())
        self.assertNotIn("it", i18n.languages())
        self.assertIn("nested too deeply", str(said.call_args_list))
        self.assertIn("bigger than", str(said.call_args_list))

    def test_notes_and_deeper_groups_are_no_texts(self):
        self.load({"fr.json": {"_name": "Français", "_notes": {"Save": "x"},
                               "Menu": {"Save": "Enregistrer", "_about": "y", "Deeper": {"Cancel": "Annuler"}}}})
        self.assertEqual(i18n._texts["fr"], {"_name": "Français", "Save": "Enregistrer"})


class Writing(unittest.TestCase):
    def test_stop_while_writing_keeps_the_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "fr.json", '{"_name": "Français", "Menu": {"Save": "Enregistrer"}}')
            before = read(folder, "fr.json")
            with mock.patch("os.fsync", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                languages.sync("fr", folder, quiet=True)
            self.assertEqual(read(folder, "fr.json"), before)
            self.assertEqual(os.listdir(folder), ["fr.json"])  # no leftover .new file

    def test_removed_translations_are_listed(self):
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "fr.json", '{"_name": "Français", "Menu": {"Sauve mich": "Enregistrer"}}')
            with mock.patch("builtins.print") as said:
                languages.sync("fr", folder)
            self.assertIn('"Sauve mich": "Enregistrer"', str(said.call_args_list))


if __name__ == "__main__":
    unittest.main()
