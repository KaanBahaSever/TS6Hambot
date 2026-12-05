"""
Translations. The code contains the English texts, they are also the key. For every other language there is a file in
the folder languages/ next to start.py, e.g. languages/de.json: a short guide, then the texts grouped by page, the
translations lined up in one column (tools/languages.py writes the file that way):

    {
      "_name": "Deutsch",
      "Menu, page frame and sign-in": {
        "Sign in":                                      "Anmelden",
        "Connected to {address}":                       "Verbunden mit {address}"
      }
    }

A flat file without groups works too. A new language: python tools/languages.py fr, translate, restart the bot. If a
text is missing, it shows in English. So does a translation that doesn't fit (see fits()).

Language files come from outside translators, so a translation is checked before it is used: it may only use the
{placeholders} and HTML tags of the English text, no {name.attribute}, {name[key]} or {name:format} of its own (they
could read the bot's settings or build huge texts), and no extra < > " ' that could open a tag or end an attribute.
"""

import json
import os
import re
import string
import threading

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "languages")
DEFAULT = "en"
_texts = {}
_names = {"en": "English"}
_local = threading.local()
_global = {"code": DEFAULT}
_heads = {}


class _Rest(dict):
    """Leaves {placeholders} for which no value comes (e.g. “{name} becomes the name” in the help text)."""

    def __missing__(self, key):
        return "{" + key + "}"


_TAG = re.compile(r"</?[A-Za-z]+[^<>]*>")
_APOSTROPHE = re.compile(r"(</?[A-Za-z]+[^<>]*>)|'")
_MARKUP = "<>\"'"  # outside the tags only as often as in the English text: they could open a tag or end an attribute
_FORMATTER = string.Formatter()
CODE = re.compile(r"[a-z]{2}(-[a-z]{2})?")
MAX_BYTES = 2_000_000  # a language file is about 250 KB


def _fields(text):
    """The {fields} of a text with their conversion and format, sorted. Raises ValueError for broken braces."""
    return sorted((field, conversion or "", spec or "")
                  for _text, field, spec, conversion in _FORMATTER.parse(text) if field is not None)


def tidy(english, translated):
    """A straight apostrophe the English text doesn't have becomes ’ (l'adresse → l’adresse), outside the tags."""
    if "'" in _TAG.sub("", english):
        return translated
    return _APOSTROPHE.sub(lambda m: m.group(1) or "’", translated)


def fits(english, translated):
    """
    Whether a translation is safe to show: exactly the {fields} of the English text (with their format), the same HTML
    tags (order may change), and outside the tags no < > " ' more often than in the English text.
    """
    try:
        if _fields(english) != _fields(translated):
            return False
    except ValueError:  # e.g. {name}} or a single {
        return False
    if sorted(_TAG.findall(english)) != sorted(_TAG.findall(translated)):
        return False
    english, translated = _TAG.sub("", english), _TAG.sub("", translated)
    return all(translated.count(c) <= english.count(c) for c in _MARKUP)


def flatten(data):
    """{English: translation} from a language file, flat or with one level of groups. Notes (keys with _) stay out,
    except _name at the top."""
    found = {}
    for key, value in data.items():
        if key.startswith("_") and key != "_name":
            continue
        if isinstance(value, dict) and key != "_name":
            found.update({k: v for k, v in value.items() if isinstance(v, str) and v and not k.startswith("_")})
        elif isinstance(value, str) and value:
            found[key] = value
    return found


def read_file(path):
    """{English: translation} of a language file. Raises OSError or ValueError (the message names line and column)."""
    if os.path.getsize(path) > MAX_BYTES:
        raise ValueError(f"the file is bigger than {MAX_BYTES // 1_000_000} MB")
    with open(path, encoding="utf-8-sig") as f:
        try:
            data = json.load(f)
        except RecursionError:
            raise ValueError("the file is nested too deeply") from None
    if not isinstance(data, dict):
        raise ValueError("the file has to start with { and end with }")
    return flatten(data)


def files():
    """{code: path} of all language files."""
    found = {}
    if os.path.isdir(FOLDER):
        for file in sorted(os.listdir(FOLDER)):
            code, ending = os.path.splitext(file)
            code = code.lower()
            if ending == ".json" and CODE.fullmatch(code) and code != "en":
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
            texts = read_file(path)
        except (OSError, ValueError) as err:
            print(f"Language file {file} skipped: {err}. python tools/languages.py {code} helps to find it.", flush=True)
            continue
        texts = {k: v if k == "_name" else tidy(k, v) for k, v in texts.items()}
        wrong = [k for k, v in texts.items() if k != "_name" and not fits(k, v)]
        for k in wrong:
            del texts[k]
        if wrong:
            print(f"Language file {file}: {len(wrong)} texts shown in English, their {{placeholders}}, tags or quotes "
                  f"differ. python tools/languages.py {code} lists them.", flush=True)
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
    translated = _texts.get(code, {}).get(text) if code != "en" else None
    if not values:
        return translated or text
    if translated:
        try:
            return translated.format_map(_Rest(values))
        except (ValueError, KeyError, IndexError, AttributeError, TypeError):
            pass  # shown in English instead, the page stays whole
    return text.format_map(_Rest(values))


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
