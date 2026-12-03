"""Look of the website: light or dark and the color. Every account picks its own, the admin sets the color that applies
without an own choice."""

from ..common import log, save_settings
from ..icons import ICONS
from .layout import _svg, e, hidden, li, LOGO_SYMBOL, SVG_ICONS, THEMES
from .accounts import LOCK
from ..i18n import mark, tr, tr_bot


# Name -> (label, main color, logo top, logo bottom). The other shades of each color are in style.css under
# :root.f-<name>. Red and yellow are missing on purpose: the page shows errors in red and warnings in yellow.
COLORS = {"mint": ("Mint", "#6ff0c3", "#6fe0d0", "#1f8f9a"), "pink": (mark("Pink"), "#ff8fcf", "#ffa3d6", "#c8467f"),
          "purple": (mark("Purple"), "#b58cff", "#c9a8ff", "#6e45c8"), "blue": (mark("Blue"), "#6fb6ff", "#8fc4ff", "#2f6fd0"),
          "orange": ("Orange", "#ffaa5c", "#ffc27f", "#d0702f"), "green": (mark("Green"), "#8fe36f", "#a8ef8f", "#3f9a2f")}
DEFAULT = "mint"
# Dot in the color picker (instead of style="--color:…", which the Content Security Policy does not allow)
COLOR_CSS = "".join(f".fp-{name}{{--color:{hex_}!important}}" for name, (_, hex_, _, _) in COLORS.items())

# The built-in logo in every color (/icon/logo_pink.svg etc.)
for _name, (_, _, _top, _bottom) in COLORS.items():
    SVG_ICONS[f"logo_{_name}"] = _svg(_top, _bottom, LOGO_SYMBOL)


def color_valid(name):
    return name if name in COLORS else ""


def logo(color):
    """An own logo.png in hambot/icons wins, otherwise the built-in logo in the page color."""
    return "logo" if "logo" in ICONS else f"logo_{color_valid(color) or DEFAULT}"


# Light or dark (My account → Appearance): value -> label. "" follows the device. Only per account: the sign-in page
# and accounts without a choice follow the device.
THEME_NAMES = {"": mark("System"), "light": mark("Light"), "dark": mark("Dark")}


class ColorPages:
    """Part of Website: light or dark and the color picker under “My account”."""

    def theme(self):
        """Light, dark or "" (like the device) for this request: the account's own choice."""
        own = (self.account or {}).get("theme")
        return own if own in THEMES else ""

    def theme_switch(self):
        """
        Head of every page: one click between light and dark, saved for the account. style.css shows the sun while the
        page is dark and the moon while it is light (also with “System”). script.js switches right away and saves in
        the background, without script the form does it. Not on the page for the own password: /color waits until then.
        """
        def button(value, ic, text):
            return (f"<button class='ibtn to-{value}' name=theme value={value} aria-label='{e(text)}' title='{e(text)}'>"
                    f"{li(ic)}</button>")
        return (f"<form method=post action=/color class=theme-switch>{hidden(op='theme')}"
                + button("light", "sun", tr("Switch to light")) + button("dark", "moon", tr("Switch to dark")) + "</form>")

    def default_color(self):
        return color_valid(self.bot.s["website"].get("color")) or DEFAULT

    def color(self):
        """The color for this request: the account's own, otherwise the default (also on the sign-in page)."""
        own = color_valid((self.account or {}).get("color"))
        return own or self.default_color()

    def color_form(self):
        own = color_valid(self.account.get("color"))
        default = self.default_color()

        def choice(field, current, with_default):
            dots = [("", tr("Same as everyone ({color})", color=tr(COLORS[default][0])), default)] if with_default else []
            dots += [(name, tr(text), name) for name, (text, _, _, _) in COLORS.items()]
            return "".join(f"<label class=choice><input type=radio name={field} value='{e(name)}'"
                           f"{' checked' if name == current else ''}><span class=fp-{color}>{e(text)}</span></label>"
                           for name, text, color in dots)

        # div instead of label around it: every choice is already its own label, and labels can't be nested.
        theme = self.theme()
        themes = "".join(f"<label class=choice><input type=radio name=theme value='{e(name)}'"
                         f"{' checked' if name == theme else ''}><span>{tr(text)}</span></label>"
                         for name, text in THEME_NAMES.items())
        parts = (f"<div class='field broad'><span>{tr('Light or dark')}</span><div class=chips>{themes}</div>"
                 f"<small>{tr('Only for you. “System” follows the setting of your device.')}</small></div>")
        parts += (f"<div class='field broad'><span>{tr('My color')}</span><div class='chips color_picker'>{choice('color', own, True)}</div>"
                 f"<small>{tr('Only for you, on every device you sign in with.')}</small></div>")
        if self.is_admin():
            parts += (f"<div class='field broad'><span>{tr('Color for everyone')}</span><div class='chips color_picker'>"
                      f"{choice('default', default, False)}</div>"
                      f"<small>{tr('Applies to everyone who hasn’t picked their own, and to the sign-in page.')}</small></div>")
        return (f"<form method=post action=/color class='panel once'><div class=ph><h2>{tr('Appearance')}</h2></div>"
                f"<div class=form>{parts}</div><div class=footer><button class='btn primary'>{tr('Save')}</button></div></form>")

    def change_color(self, form):
        """My account → Appearance: light or dark, own color and (admin only) the color for everyone."""
        if form.get("op") == "theme":
            return self.switch_theme(form)
        theme = str(form.get("theme", ""))
        if theme not in THEMES:
            return tr("This choice doesn't exist.")
        own = str(form.get("color", ""))
        if own and own not in COLORS:
            return tr("This color doesn't exist.")
        default = str(form.get("default", "")) if self.is_admin() else ""
        if default and default not in COLORS:
            return tr("This color doesn't exist.")
        with LOCK:
            if theme:
                self.account["theme"] = theme
            else:
                self.account.pop("theme", None)
            if own:
                self.account["color"] = own
            else:
                self.account.pop("color", None)
            old = self.default_color()
            if default:
                self.bot.s["website"]["color"] = default
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        if default and default != old:
            log(tr_bot("Website: {name} set the color for everyone to {color}.", name=self.account["name"], color=tr_bot(COLORS[default][0])))
        return tr("Appearance saved.")

    def switch_theme(self, form):
        """The switch in the head: only light or dark, the colors stay. No notice, the page itself shows the change."""
        theme = str(form.get("theme", ""))
        if theme not in ("light", "dark"):
            return tr("This choice doesn't exist.")
        with LOCK:
            self.account["theme"] = theme
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        return ""
