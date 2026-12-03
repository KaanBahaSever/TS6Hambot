"""Language files: plain text grouped by page, short guide on top, placeholder check."""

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

GERMAN = os.path.join(ROOT, "languages", "de.txt")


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
            write(folder, "de.txt", committed)
            with mock.patch("builtins.print"):
                missing, broken = languages.sync("de", folder, quiet=True)
            self.assertEqual(read(folder, "de.txt"), committed, "run python tools/languages.py")
        self.assertEqual((missing, broken), ([], []))

    def test_layout_guide_groups_and_one_column(self):
        with open(GERMAN, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertTrue(lines[0].startswith("// TS6Hambot language file"))
        self.assertIn('Language name                                     = "Deutsch"', lines)
        self.assertIn('Save                                              = "Speichern"', lines)
        headings = [lines[i + 1][3:] for i, x in enumerate(lines[:-1]) if x == languages.RULE and lines[i + 2] != ""
                    and lines[i - 1] == ""]
        self.assertEqual(headings, [name for name, _a, _f in languages.GROUPS])
        for text in lines:
            if text and not text.startswith("//") and " = \"" in text:
                self.assertEqual(text.index("= \""), languages.COLUMN, text)

    def test_long_text_on_its_own_line(self):
        long = "This page runs without https. Passwords travel unencrypted. The bot's console says what is wrong."
        self.assertEqual(languages.line(long, "Ohne https."), long + "\n" + " " * languages.COLUMN + '= "Ohne https."')
        self.assertEqual(languages.line("Save", ""), "Save".ljust(languages.COLUMN) + '= ""')

    def test_new_language_is_a_template(self):
        with tempfile.TemporaryDirectory() as folder:
            missing, broken = languages.sync("fr", folder, quiet=True)
            texts, problems = i18n.read_file(os.path.join(folder, "fr.txt"))
            self.assertIn("python tools/languages.py fr", read(folder, "fr.txt"))
        self.assertEqual((texts, problems), ({"_name": "fr"}, []))
        self.assertEqual(len(missing), sum(len(t) for _n, _a, t in languages.grouped()))
        self.assertEqual(broken, [])

    def test_old_json_file_is_converted(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "fr.json"), "w", encoding="utf-8") as f:
                json.dump({"_name": "Français", "Save": "Enregistrer", "Not used any more": "x"}, f)
            languages.sync("fr", folder, quiet=True)
            texts, _problems = i18n.read_file(os.path.join(folder, "fr.txt"))
            self.assertFalse(os.path.exists(os.path.join(folder, "fr.json")))
        self.assertEqual(texts, {"_name": "Français", "Save": "Enregistrer"})

    def test_file_with_broken_line_is_not_rewritten(self):
        broken = 'Language name = "Français"\nSave          = "Enregistrer\nCancel        = "Annuler"\n'
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "fr.txt", broken)
            with mock.patch("builtins.print") as said:
                _missing, problems = languages.sync("fr", folder)
            self.assertEqual(read(folder, "fr.txt"), broken)
        self.assertEqual(problems, ["line 2"])
        self.assertIn("line 2", str(said.call_args_list))

    def test_refuses_odd_language_codes(self):
        for code in ("en", "../x", "french"):
            run = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "languages.py"), code],
                                 capture_output=True, text=True, cwd=ROOT)
            self.assertNotEqual(run.returncode, 0, code)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "x.txt")))


class Reading(unittest.TestCase):
    def test_text_layout(self):
        texts, problems = i18n.read_text("\n".join([
            "// comment",
            'Language name      = "Français"',
            'Save               = "Enregistrer"',
            '"  Key: {key}"     = "  Clé : {key}"',
            "A long text that stands alone",
            '                   = "Un long texte avec des "guillemets""',
            'Empty              = ""',
            'Two\\nlines         = "Deux\\nlignes"',
            'Path               = "C:\\\\bot"',
        ]))
        self.assertEqual(problems, [])
        self.assertEqual(texts, {"_name": "Français", "Save": "Enregistrer", "  Key: {key}": "  Clé : {key}",
                                 "A long text that stands alone": 'Un long texte avec des "guillemets"',
                                 "Two\nlines": "Deux\nlignes", "Path": "C:\\bot"})

    def test_problems_have_line_numbers(self):
        _texts, problems = i18n.read_text('Save = "Enregistrer\n\nCancel = "Annuler"\nCancel = "Annuler"\n')
        self.assertEqual([n for n, _p in problems], [1, 4])

    def test_every_text_survives_writing_and_reading(self):
        texts = {t: "x" + t for _n, _a, group in languages.grouped() for t in group}
        source = "\n".join(languages.line(t, v) for t, v in texts.items())
        read_back, problems = i18n.read_text(source)
        self.assertEqual(problems, [])
        self.assertEqual(read_back, texts)


class Loading(unittest.TestCase):
    def load(self, files):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in files.items():
                write(folder, name, text)
            with mock.patch.object(i18n, "FOLDER", folder), mock.patch("builtins.print") as said:
                i18n.load()
        self.addCleanup(i18n.load)
        return said

    def test_text_file_old_json_and_text_wins(self):
        self.load({"fr.txt": 'Language name = "Français"\nLanguage = "Langue"\n',
                   "fr.json": json.dumps({"_name": "Old", "Language": "Vieux"}),
                   "it.json": json.dumps({"_name": "Italiano", "Language": "Lingua"})})
        self.assertEqual(i18n.tr_in("fr", "Language"), "Langue")
        self.assertEqual(i18n.tr_in("it", "Language"), "Lingua")
        self.assertEqual(i18n.languages(), {"en": "English", "fr": "Français", "it": "Italiano"})

    def test_translation_without_its_placeholders_shows_english(self):
        said = self.load({"fr.txt": "\n".join([
            'Hello {name}               = "Bonjour {nom}"',
            'Welcome <b>{name}</b>      = "Bienvenue {name}"',
            '{count} people, {name}     = "{name}, {count} personnes"',
            'Broken line                = "oops',
        ])})
        self.assertEqual(i18n.tr_in("fr", "Hello {name}", name="Kim"), "Hello Kim")
        self.assertEqual(i18n.tr_in("fr", "Welcome <b>{name}</b>", name="Kim"), "Welcome <b>Kim</b>")
        self.assertEqual(i18n.tr_in("fr", "{count} people, {name}", count=3, name="Kim"), "Kim, 3 personnes")
        self.assertIn("3 texts shown in English", str(said.call_args))

    def test_fits(self):
        self.assertTrue(i18n.fits("Turn on {name}", "{name} einschalten"))
        self.assertFalse(i18n.fits("Turn on {name}", "Einschalten"))
        self.assertFalse(i18n.fits("<b>{a}</b> b", "{a} b"))
        self.assertTrue(i18n.fits("no placeholder", "kein Platzhalter"))  # release-check: ok


if __name__ == "__main__":
    unittest.main()
