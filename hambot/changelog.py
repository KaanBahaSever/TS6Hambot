"""
What's new: reads CHANGELOG.md (English) or CHANGELOG.<code>.md (e.g. CHANGELOG.de.md) next to start.py. The bot reads
its own file, it does not ask GitHub: so it also works when the bot was updated from a branch.

Format (short, on purpose):

    ## 1.1.0 (Beta) · 2026-12-03
    ### New
    - One entry. Lines that start with two spaces belong to the entry above.

The files come from the repo, but the page escapes everything anyway; only `code`, **bold** and [links](https://…)
become HTML.
"""

import html
import os
import re

from .common import BASE, VERSION

# At most this many versions show in the dashboard (the newest first); the rest is on GitHub.
SHOWN = 4
# Bigger files are not read (the changelog grows by a few KB per version).
MAX_BYTES = 512 * 1024
_cache = {}


def file_for(code):
    """CHANGELOG.<code>.md if it exists, otherwise the English one. Only plain language codes, never a path."""
    if code and re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", code) and code != "en":
        own = os.path.join(BASE, f"CHANGELOG.{code}.md")
        if os.path.isfile(own):
            return own
    return os.path.join(BASE, "CHANGELOG.md")


def inline(text):
    """Escapes the text, then `code` -> <code>, **bold** -> <b> and [text](https://…) -> a link in a new tab."""
    text = html.escape(text, quote=True)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    # Only https and only plain characters in the address: nothing can leave the attribute.
    return re.sub(r"\[([^\]]+)\]\((https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._~/%-]*)?)\)",
                  r"<a href='\2' target=_blank rel='noopener noreferrer'>\1</a>", text)


def parse(text):
    """[{"version", "date", "sections": [(title, [entry HTML])]}], newest first like in the file."""
    versions = []
    for line in text.splitlines():
        if line.startswith("## "):
            head = line[3:].strip()
            version, _, date = head.partition(" · ")
            versions.append({"version": version.strip(), "date": date.strip(), "sections": []})
        elif not versions:
            continue
        elif line.startswith("### "):
            versions[-1]["sections"].append((line[4:].strip(), []))
        elif line.startswith("- "):
            if not versions[-1]["sections"]:
                versions[-1]["sections"].append(("", []))
            versions[-1]["sections"][-1][1].append(line[2:].strip())
        elif line.startswith("  ") and line.strip() and versions[-1]["sections"] and versions[-1]["sections"][-1][1]:
            entries = versions[-1]["sections"][-1][1]
            entries[-1] += " " + line.strip()
    for v in versions:
        v["sections"] = [(inline(title), [inline(x) for x in entries]) for title, entries in v["sections"] if entries]
    return [v for v in versions if v["sections"]]


def entries(code):
    """The newest SHOWN versions in the language code (fallback English). [] if there is no readable file."""
    path = file_for(code)
    try:
        stat = os.stat(path)
        if stat.st_size > MAX_BYTES:
            return []
        key = (path, stat.st_mtime_ns, stat.st_size)
        if key not in _cache:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if len(_cache) > 8:
                _cache.clear()
            _cache[key] = parse(text)
        return _cache[key][:SHOWN]
    except (OSError, UnicodeError):
        return []


def short(version):
    """“1.1.0 (Beta)” -> “1.1.0”, for the tabs."""
    return re.sub(r"\s*\(.*?\)\s*", "", str(version)).strip() or str(version)


def is_current(version):
    return short(version) == short(VERSION)
