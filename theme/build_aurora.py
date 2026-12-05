"""Builds the colour files and preview images of the Hambot Aurora theme.

For every colour variant it writes:
- <Name>.css: the accent colours plus the aurora band, a small SVG (a soft glow
  rising from the bottom left whose top edge sinks in a flat curve to the right
  while it fades out), embedded as a data URI so the theme loads nothing from
  outside.
- <Name>.svg: the preview shown in TeamSpeak's theme picker, drawn with the same
  colours, dots and aurora as the theme.

Run after changing the shape or the colours:  python build_aurora.py
Then reinstall with install.ps1 and restart TeamSpeak.

python build_aurora.py --zip  also writes hambot-aurora-theme.zip for a release:
the theme folder with README.md, LICENSE and the images. No scripts: the download
is only files to copy, install.ps1 and this file stay in the repository."""
import base64
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).parent
HERE = ROOT / "de.hambot.aurora"
ZIP = ROOT / "hambot-aurora-theme.zip"
ZIP_FILES = ["README.md", "LICENSE"]

# name: (accent, accent dark, accent rgb, text on accent)
VARIANTS = {
    "Mint":   ("#6ff0c3", "#2bb88d", "111, 240, 195", "#04211a"),
    "Pink":   ("#ff8fcf", "#d9479b", "255, 143, 207", "#3a0a26"),
    "Violet": ("#b58cff", "#7c4fe0", "181, 140, 255", "#1d0a3d"),
    "Blue":   ("#6fb6ff", "#2f7fd9", "111, 182, 255", "#04192e"),
    "Orange": ("#ffaa5c", "#d9761f", "255, 170, 92", "#2e1600"),
    "Green":  ("#8fe36f", "#4fae2f", "143, 227, 111", "#0d2604"),
}


def band_svg(color: str) -> str:
    # A soft glow rising from the bottom edge: high in the left corner, its top
    # edge sinking in a flat curve towards the right while it grows fainter, so it
    # fades out slowly across the whole width instead of dropping off near the corner.
    glow = "M0,300 L0,40 C260,70 640,170 1200,270 L1200,300 Z"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" preserveAspectRatio="none">
<defs>
<linearGradient id="up" x1="0" y1="1" x2="0" y2="0">
<stop offset="0" stop-color="{color}" stop-opacity=".9"/>
<stop offset=".45" stop-color="{color}" stop-opacity=".35"/>
<stop offset="1" stop-color="{color}" stop-opacity="0"/>
</linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="1" y2="0">
<stop offset="0" stop-color="#fff" stop-opacity="1"/>
<stop offset=".35" stop-color="#fff" stop-opacity=".7"/>
<stop offset=".7" stop-color="#fff" stop-opacity=".35"/>
<stop offset="1" stop-color="#fff" stop-opacity=".08"/>
</linearGradient>
<mask id="m-fade"><rect width="1200" height="300" fill="url(#fade)"/></mask>
<filter id="soft" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="28"/></filter>
</defs>
<g mask="url(#m-fade)" opacity=".2">
<path d="{glow}" fill="url(#up)" filter="url(#soft)"/>
</g>
</svg>"""


def data_uri(svg: str) -> str:
    compact = " ".join(svg.split())
    return "url(\"data:image/svg+xml," + quote(compact, safe=" =:/,.-#'()") .replace("#", "%23") + "\")"


def preview_svg(acc: str, rgb: str, on: str) -> str:
    """Preview for the theme picker: side bar, channel tree and the chat with dots and aurora."""
    a = f"rgb({rgb})"
    band = "data:image/svg+xml;base64," + base64.b64encode(band_svg(acc).encode("utf-8")).decode("ascii")
    # Chat surface, where the dots and the aurora live
    cx, cw, h = 424, 600, 768

    def row(y, label, selected=False):
        fill, stroke, so = ("#202024", "#ffffff", ".1")
        tint = f'<rect x="84" y="{y}" width="320" height="34" rx="8" fill="{a}" fill-opacity=".12"/>' if selected else ""
        if selected:
            stroke, so = a, ".35"
        return (f'<rect x="84" y="{y}" width="320" height="34" rx="8" fill="{fill}" stroke="{stroke}" stroke-opacity="{so}"/>{tint}'
                f'<circle cx="104" cy="{y + 17}" r="6" fill="#85858b"/>'
                f'<text x="122" y="{y + 22}" fill="#ededed" font-size="15">{label}</text>')

    def client(y, label, talking=False):
        ring = f'<circle cx="124" cy="{y + 13}" r="10" fill="none" stroke="{a}" stroke-width="2"/>' if talking else ""
        return (f'<circle cx="124" cy="{y + 13}" r="7" fill="#3a3a40"/>{ring}'
                f'<text x="142" y="{y + 18}" fill="#a1a1a6" font-size="14">{label}</text>')

    def spacer(y, label):
        return (f'<line x1="84" y1="{y}" x2="196" y2="{y}" stroke="#fff" stroke-opacity=".12"/>'
                f'<line x1="292" y1="{y}" x2="404" y2="{y}" stroke="#fff" stroke-opacity=".12"/>'
                f'<text x="244" y="{y + 5}" text-anchor="middle" fill="#a1a1a6" font-size="14" font-weight="500">{label}</text>')

    def bubble(y, w, text, mention=False):
        if mention:
            box = f'<rect x="496" y="{y}" width="{w}" height="40" rx="10" fill="{a}" fill-opacity=".12" stroke="{a}" stroke-opacity=".4"/>'
        else:
            box = f'<rect x="496" y="{y}" width="{w}" height="40" rx="10" fill="#1b1b1e"/>'
        return (f'<circle cx="468" cy="{y + 20}" r="14" fill="#2e2e33"/>{box}'
                f'<text x="512" y="{y + 25}" fill="#ededed" font-size="15">{text}</text>')

    tree = "".join([
        row(92, "Spawn"), row(134, "Bots"), spacer(196, "Voice"),
        row(220, "Lounge", selected=True), client(262, "Alex", talking=True), client(292, "Sam"),
        row(330, "Gaming"), spacer(392, "Public"), row(416, "AFK"),
    ])
    rail = "".join(f'<rect x="18" y="{y}" width="28" height="28" rx="8" fill="#232327"/>' for y in (28, 76, 124, 172))
    chat = "".join([
        bubble(88, 236, "Welcome to the server"),
        bubble(144, 300, "@you see you in Lounge", mention=True),
        bubble(200, 196, "Stream starts at 8"),
        bubble(256, 236, "Plan on the website"),
    ])
    # The link: text colour with a thin accent underline, as in the theme
    chat += f'<rect x="566" y="285" width="76" height="1" fill="{a}"/>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="{h}" viewBox="0 0 1024 {h}" font-family="Segoe UI, sans-serif">
<defs>
<pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="12" cy="12" r="1.2" fill="#a8a8b0" fill-opacity=".22"/></pattern>
<radialGradient id="calm" cx=".55" cy=".48" r=".75" gradientTransform="translate(.55 .48) scale(1 .9333) translate(-.55 -.48)">
<stop offset=".3" stop-color="#0a0a0c" stop-opacity=".88"/><stop offset="1" stop-color="#0a0a0c" stop-opacity="0"/></radialGradient>
<radialGradient id="top" cx=".84" cy="-.04" r=".6" gradientTransform="translate(.84 -.04) scale(1 .5) translate(-.84 .04)">
<stop offset="0" stop-color="{a}" stop-opacity=".15"/><stop offset=".72" stop-color="{a}" stop-opacity="0"/></radialGradient>
<radialGradient id="corner" cx=".04" cy="1.06" r=".45" gradientTransform="translate(.04 1.06) scale(1 .6667) translate(-.04 -1.06)">
<stop offset="0" stop-color="{a}" stop-opacity=".06"/><stop offset=".7" stop-color="{a}" stop-opacity="0"/></radialGradient>
<linearGradient id="rim-top"><stop offset=".45" stop-color="{a}" stop-opacity="0"/><stop offset=".9" stop-color="{a}" stop-opacity=".45"/><stop offset="1" stop-color="{a}" stop-opacity=".25"/></linearGradient>
<linearGradient id="rim-bottom"><stop offset="0" stop-color="{a}" stop-opacity=".25"/><stop offset=".1" stop-color="{a}" stop-opacity=".45"/><stop offset=".5" stop-color="{a}" stop-opacity=".12"/><stop offset=".8" stop-color="{a}" stop-opacity="0"/></linearGradient>
<linearGradient id="rim-left" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{a}" stop-opacity=".45"/><stop offset=".18" stop-color="{a}" stop-opacity=".2"/><stop offset=".45" stop-color="{a}" stop-opacity="0"/></linearGradient>
<linearGradient id="rail-line" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".3" stop-color="#fff" stop-opacity=".08"/><stop offset=".7" stop-color="#fff" stop-opacity=".08"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
</defs>
<rect width="1024" height="{h}" fill="#0a0a0c"/>
<rect x="{cx}" width="{cw}" height="{h}" fill="url(#dots)"/>
<rect x="{cx}" width="{cw}" height="{h}" fill="url(#calm)"/>
<rect x="{cx}" width="{cw}" height="{h}" fill="url(#top)"/>
<image href="{band}" x="{cx}" y="{h * 0.45:.0f}" width="{cw}" height="{h * 0.55:.0f}" preserveAspectRatio="none"/>
<rect x="{cx}" width="{cw}" height="{h}" fill="url(#corner)"/>
<rect x="{cx}" y="0" width="{cw}" height="1" fill="url(#rim-top)"/>
<rect x="{cx}" y="{h - 1}" width="{cw}" height="1" fill="url(#rim-bottom)"/>
<rect x="{cx}" y="0" width="1" height="{h}" fill="url(#rim-left)"/>
<rect x="0" y="0" width="64" height="{h}" fill="#0d0d0f"/>
<rect x="63" y="0" width="1" height="{h}" fill="url(#rail-line)"/>
{rail}<rect x="0" y="81" width="3" height="18" rx="1.5" fill="{a}"/>
<rect x="16" y="{h - 60}" width="32" height="32" rx="10" fill="{a}"/>
<rect x="64" y="0" width="360" height="{h}" fill="#121215"/>
<text x="84" y="52" fill="#ededed" font-size="17" font-weight="600">TeamSpeak 6 Server</text>
{tree}
<rect x="84" y="{h - 64}" width="160" height="36" rx="10" fill="{a}"/>
<text x="164" y="{h - 40}" text-anchor="middle" fill="{on}" font-size="15" font-weight="500">+ Create channel</text>
<text x="452" y="52" fill="#ededed" font-size="17" font-weight="600">Lounge</text>
{chat}
<rect x="452" y="{h - 72}" width="544" height="44" rx="10" fill="#1b1b1e" stroke="#ffffff" stroke-opacity=".12"/>
<text x="472" y="{h - 44}" fill="#85858b" font-size="15">Send message</text>
</svg>
"""


def main():
    for name, (acc, dark, rgb, on) in VARIANTS.items():
        css = f"""@import url(hambot.css);

:root,
::after,
::before {{
  --hb-accent: {acc};
  --hb-accent-dark: {dark};
  --hb-accent-rgb: {rgb};
  --hb-on-accent: {on};
  /* Generated by build_aurora.py */
  --hb-aurora-band: {data_uri(band_svg(acc))};
}}
"""
        (HERE / f"{name}.css").write_text(css, encoding="utf-8", newline="\n")
        (HERE / f"{name}.svg").write_text(preview_svg(acc, rgb, on), encoding="utf-8", newline="\n")
        print(f"{name}.css and {name}.svg written")


def build_zip():
    """The release download: everything in a folder hambot-aurora-theme, install.ps1 next to de.hambot.aurora."""
    files = (sorted(f for f in HERE.iterdir() if f.is_file()) + [ROOT / name for name in ZIP_FILES]
             + sorted((ROOT / "images").glob("*.png")))  # the README shows them
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, "hambot-aurora-theme/" + f.relative_to(ROOT).as_posix())
    print(f"{ZIP.name} written ({len(files)} files)")


if __name__ == "__main__":
    main()
    if "--zip" in sys.argv[1:]:
        build_zip()
