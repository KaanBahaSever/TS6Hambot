"""
Translations. The code contains the English texts, they are also the key. For every other language there is a text file
in the folder languages/ next to start.py, e.g. languages/de.txt: a short guide in // comments, then the texts grouped by
page, the English on the left, the translation in quotes on the right, all = in one column:

    Language name                                     = "Deutsch"
    Sign in                                           = "Anmelden"
    Connected to {address}                            = "Verbunden mit {address}"

A text too long for the column stands alone, its = "…" line follows. A new language: python tools/languages.py fr,
translate, restart the bot. If a text is missing, it shows in English. So does a translation whose {placeholders} or
HTML tags differ from the English text. Old .json files ({"English": "translation"}) still work.

Language files count as code: they may contain HTML like <b> and come only from the repo or from the server's admin.
"""

import json
import os
import re
import threading

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "languages")
DEFAULT = "en"
LANGUAGE_NAME = "Language name"
_texts = {}
_names = {"en": "English"}
_local = threading.local()
_global = {"code": DEFAULT}
_heads = {}


class _Rest(dict):
    """Leaves {placeholders} for which no value comes (e.g. “{name} becomes the name” in the help text)."""

    def __missing__(self, key):
        return "{" + key + "}"


_PLACEHOLDER = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
_TAG = re.compile(r"</?[A-Za-z]+[^<>]*>")
_LINE = re.compile(r'^(.*?)\s+=\s+"(.*)"\s*$')
_NEXT = re.compile(r'^\s*=\s+"(.*)"\s*$')
CODE = re.compile(r"[a-z]{2}(-[a-z]{2})?")


def fits(english, translated):
    """Whether a translation keeps the {placeholders} and HTML tags of the English text (order may change)."""
    return all(sorted(p.findall(english)) == sorted(p.findall(translated)) for p in (_PLACEHOLDER, _TAG))


def escape(text):
    """A text for one line of a language file: backslash and line break written as \\\\ and \\n."""
    return text.replace("\\", "\\\\").replace("\n", "\\n")


def _unescape(text):
    return re.sub(r"\\([\\n])", lambda m: "\n" if m.group(1) == "n" else "\\", text)


def _key(text):
    """English text from the left side: in quotes when it starts or ends with spaces."""
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1]
    text = _unescape(text)
    return "_name" if text == LANGUAGE_NAME else text


def read_text(source):
    """{English: translation} and [(line number, problem)] from a language file in the text layout."""
    found, problems, pending = {}, [], None

    def unread():
        problems.append((pending[0], "line not understood: is a quote or the = missing?"))

    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            if pending:
                unread()
                pending = None
            continue
        following = _NEXT.match(line)
        if following and pending:
            key, value = _key(pending[1]), following.group(1)
            pending = None
        else:
            if pending:
                unread()
                pending = None
            whole = _LINE.match(line)
            if not whole:
                pending = (number, stripped)
                continue
            key, value = _key(whole.group(1).strip()), whole.group(2)
        if key in found:
            problems.append((number, "this text appears twice, the last one counts"))
        if value:
            found[key] = _unescape(value)
    if pending:
        unread()
    return found, problems


def flatten(data):
    """{English: translation} from an old .json language file, with or without groups. Notes (keys with _) stay out."""
    found = {}
    for key, value in data.items():
        if isinstance(value, dict):
            found.update({k: v for k, v in flatten(value).items() if k != "_name"})
        elif isinstance(value, str) and value and (key == "_name" or not key.startswith("_")):
            found[str(key)] = value
    return found


def read_file(path):
    """{English: translation} and problems of a .txt or old .json language file. Raises OSError/ValueError."""
    with open(path, encoding="utf-8-sig") as f:
        source = f.read()
    if path.endswith(".json"):
        data = json.loads(source)
        return (flatten(data), []) if isinstance(data, dict) else ({}, [(1, "not a JSON object")])
    return read_text(source)


def files():
    """{code: path} of all language files, .txt before an old .json of the same language."""
    found = {}
    if os.path.isdir(FOLDER):
        for file in sorted(os.listdir(FOLDER)):
            code, ending = os.path.splitext(file)
            code = code.lower()
            if ending in (".txt", ".json") and CODE.fullmatch(code) and code != "en":
                if ending == ".txt" or code not in found:
                    found[code] = os.path.join(FOLDER, file)
    return found


def load():
    """Reads all language files. The bot skips broken files and texts and says so in the console."""
    _texts.clear()
    _heads.clear()
    _names.clear()
    _names["en"] = "English"
    for code, path in files().items():
        file = os.path.basename(path)
        try:
            texts, problems = read_file(path)
        except (OSError, ValueError) as err:
            print(f"Language file {file} skipped: {err}", flush=True)
            continue
        wrong = [k for k, v in texts.items() if k != "_name" and not fits(k, v)]
        for k in wrong:
            del texts[k]
        if wrong or problems:
            print(f"Language file {file}: {len(wrong) + len(problems)} texts shown in English (line not understood or "
                  f"{{placeholders}}/tags differ). python tools/languages.py {code} lists them.", flush=True)
        _texts[code] = texts
        _names[code] = texts.get("_name") or code


def languages():
    """{code: name} of all languages there are (English always)."""
    return dict(_names)


def is_valid(code):
    return code if code in _names else ""


def set_global(code):
    """Language of the bot (console, messages in TeamSpeak, sign-in page)."""
    _global["code"] = is_valid(code) or DEFAULT


def put(code):
    """Language for this request (this thread), e.g. that of the signed-in account. Empty = the bot's."""
    _local.code = is_valid(code)


def current():
    return getattr(_local, "code", "") or _global["code"]


def _translate(code, text, values):
    if code != "en":
        text = _texts.get(code, {}).get(text) or text
    return text.format_map(_Rest(values)) if values else text


# The text is positional-only (“/”): then a placeholder may also be called {text} or {code}, as in
# tr_bot("Trap: {text}", text=…), without clashing with the name of the parameter.
def tr(text, /, **values):
    """Text in the current language. Values are filled in afterwards: tr("Hello {name}", name=e(name))."""
    return _translate(current(), text, values)


def tr_in(code, text, /, **values):
    """Text in a given language."""
    return _translate(is_valid(code) or DEFAULT, text, values)


def all_translations(text):
    """The English text and all its translations (to tell whether a default text is still unchanged)."""
    return {text} | {t[text] for t in _texts.values() if t.get(text)}


def tr_bot(text, /, **values):
    """Text in the bot's language, no matter who uses the page right now: console, activity, messages in TeamSpeak."""
    return _translate(_global["code"], text, values)


def starts_like(text, starts):
    """
    Whether text starts with one of the English starts, also translated: for that the translations of all texts count
    whose English key starts like that, up to the first {placeholder}. For checks like “does this sound like an error?”.
    """
    text = str(text or "")
    if text.startswith(tuple(starts)):
        return True
    code = current()
    if code == "en":
        return False
    keyname = (code, tuple(starts))
    if keyname not in _heads:
        header_list = set()
        for de, translated in _texts.get(code, {}).items():
            if de.startswith(tuple(starts)):
                head = translated.split("{", 1)[0]
                if len(head) >= 4:
                    header_list.add(head)
        _heads[keyname] = tuple(header_list)
    return text.startswith(_heads[keyname]) if _heads[keyname] else False


def selection(key):
    """{English: translated} for these keys in the current language (for script.js). Empty in English."""
    text_map = _texts.get(current(), {})
    return {k: text_map[k] for k in key if k in text_map}


def mark(text):
    """Marks a fixed text (e.g. menu items) that is only translated with tr(text) when shown."""
    return text


load()
