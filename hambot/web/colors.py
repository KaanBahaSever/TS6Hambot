"""Color of the website: every account picks its own, the admin sets what applies without an own choice."""

from ..common import log, save_settings
from ..icons import ICONS
from .layout import _svg, e, LOGO_SYMBOL, SVG_ICONS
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


class ColorPages:
    """Part of Website: color picker under “My account”."""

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

        # div instead of label around it: every color is already its own label, and labels can't be nested.
        parts = (f"<div class='field broad'><span>{tr('My color')}</span><div class='chips color_picker'>{choice('color', own, True)}</div>"
                 f"<small>{tr('Only for you, on every device you sign in with.')}</small></div>")
        if self.is_admin():
            parts += (f"<div class='field broad'><span>{tr('Color for everyone')}</span><div class='chips color_picker'>"
                      f"{choice('default', default, False)}</div>"
                      f"<small>{tr('Applies to everyone who hasn’t picked their own, and to the sign-in page.')}</small></div>")
        return (f"<form method=post action=/color class='panel once'><div class=ph><h2>{tr('Page color')}</h2></div>"
                f"<div class=form>{parts}</div><div class=footer><button class='btn primary'>{tr('Save color')}</button></div></form>")

    def change_color(self, form):
        own = str(form.get("color", ""))
        if own and own not in COLORS:
            return tr("This color doesn't exist.")
        default = str(form.get("default", "")) if self.is_admin() else ""
        if default and default not in COLORS:
            return tr("This color doesn't exist.")
        with LOCK:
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
        return tr("Color saved.")
