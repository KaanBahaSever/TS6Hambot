"""What's new: the version at the bottom of the menu, the “New” chip and the changelog as a dialog in the middle."""

from .. import changelog, i18n, update
from ..common import save_settings, VERSION
from .accounts import LOCK
from .layout import e, hidden, li
from ..i18n import tr


class ChangelogPages:
    """Part of Website. Every account sees the chip until it opened the changelog of the running version once."""

    def changelog_unread(self):
        versions = changelog.entries(i18n.current())
        return bool(versions) and changelog.is_current(versions[0]["version"]) and \
            (self.account or {}).get("seen_version") != VERSION

    def version_line(self):
        """Bottom of the menu: “Version 1.1.0 (Beta)”, with “New” after an update. Opens the changelog."""
        text = f"{li('info')}<span>{tr('Version {version}', version=e(VERSION))}</span>"
        if not changelog.entries(i18n.current()):
            return f"<div class=version>{text}</div>"
        chip = f"<span class=new-chip>{tr('New')}</span>" if self.changelog_unread() else ""
        return (f"<a class=version href=#changelog data-changelog aria-haspopup=dialog "
                f"aria-label='{tr('Version {version}', version=e(VERSION))}: {tr('What’s new')}'>{text}{chip}</a>")

    def changelog_dialog(self):
        """
        The dialog in the middle, in every page (closed). With script.js it opens as a modal; without script the link
        #changelog shows it (:target). Tabs for the versions are radio buttons, style.css shows the chosen one.
        """
        versions = changelog.entries(i18n.current())
        if not versions:
            return ""
        tabs = len(versions) > 1
        choice = "".join(f"<input type=radio class=cl-choice name=cl-v id=cl-v{i}{' checked' if i == 1 else ''}>"
                         for i in range(1, len(versions) + 1)) if tabs else ""
        seg = ("<div class='seg cl-seg'>" + "".join(f"<label for=cl-v{i}>{e(changelog.short(v['version']))}</label>"
                                                   for i, v in enumerate(versions, 1)) + "</div>") if tabs else ""
        parts = ""
        for i, v in enumerate(versions, 1):
            sections = "".join((f"<h3>{title}</h3>" if title else "") + "<ul class=new-list>"
                               + "".join(f"<li>{x}</li>" for x in entries) + "</ul>" for title, entries in v["sections"])
            date = f"<small class=dim>{e(v['date'])}</small>" if v["date"] else ""
            # cl-v1 … cl-v4 are in style.css (SHOWN versions at most)
            parts += (f"<section class='cl-part cl-v{i}'><div class=cl-title><b>{tr('Version {version}', version=e(v['version']))}"  # release-check: ok
                      f"</b>{date}</div>{sections}</section>")
        more = ""
        if update.REPO:
            name = "CHANGELOG.de.md" if i18n.current() == "de" else "CHANGELOG.md"
            more = (f"<a class='btn quiet' href='https://github.com/{e(update.REPO)}/blob/main/{name}' target=_blank "
                    f"rel='noopener noreferrer'>{li('right')}{tr('All versions on GitHub')}</a>")
        close = tr("Close")
        return (f"<dialog class=changelog id=changelog aria-labelledby=changelog-t><div class=cl-box>"
                f"<div class=cl-head><h2 id=changelog-t>{tr('What’s new')}</h2>"
                f"<form method=post action=/changelog>{hidden(op='seen')}<button class=ibtn data-changelog-close "
                f"aria-label='{close}' title='{close}'>{li('x')}</button></form></div>"
                f"<div class=cl-body>{choice}{seg}<div class=cl-parts>{parts}</div></div>"
                f"<div class=cl-foot>{more}<form method=post action=/changelog>{hidden(op='seen')}"
                f"<button class='btn primary' data-changelog-close>{close}</button></form></div></div></dialog>")

    def changelog_seen(self):
        """The account opened the changelog: the chip goes away until the next version."""
        if self.account.get("seen_version") == VERSION:
            return
        with LOCK:
            self.account["seen_version"] = VERSION
            try:
                save_settings(self.bot.s)
            except OSError:
                pass   # only the chip, it comes back after a restart
