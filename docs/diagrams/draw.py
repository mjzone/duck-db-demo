"""Tiny SVG helper: boxes, arrows, text and official AWS icons, rendered to PNG by headless Chrome."""
import base64
import os
import shutil
import subprocess
import urllib.request
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
CACHE = HERE / ".cache"
IMAGES = HERE.parent / "images"
ICONS = "https://unpkg.com/aws-icons@3.3.0/icons/{}.svg"
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

INK, MUTED, LINE = "#1b2430", "#56616f", "#8a94a3"
ORANGE, BLUE, GREEN, PURPLE, GREY = "#c2570c", "#1d5fbf", "#2f7d32", "#6d3fc0", "#6b7480"
FILL = {ORANGE: "#fff4ea", BLUE: "#eef4fd", GREEN: "#eef8ee", PURPLE: "#f4effd", GREY: "#f6f7f9"}


def icon_uri(name: str) -> str:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / (name.replace("/", "_") + ".svg")
    if not f.exists():
        with urllib.request.urlopen(ICONS.format(name)) as r:
            f.write_bytes(r.read())
    return "data:image/svg+xml;base64," + base64.b64encode(f.read_bytes()).decode()


class Canvas:
    """No titles in here: the page around the picture supplies the heading and the caption."""

    def __init__(self, w: int, h: int, top: int = 0):
        """Draws the band from y=top to y=h, so a layout can be cropped without moving its shapes."""
        self.w, self.top, self.h, self.items, self.colors = w, top, h - top, [], set()

    def text(self, x, y, s, size=17, color=INK, weight=400, anchor="start", mono=False):
        font = "ui-monospace, Menlo, monospace" if mono else "-apple-system, 'Helvetica Neue', Arial, sans-serif"
        self.items.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
                          f'fill="{color}" text-anchor="{anchor}">{escape(s)}</text>')

    def lines(self, x, y, rows, size=17, color=INK, gap=1.4, **kw):
        for i, row in enumerate(rows):
            self.text(x, y + i * size * gap, row, size, color, **kw)

    def box(self, x, y, w, h, color=GREY, dashed=False, fill=None, r=12):
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or FILL.get(color, "#fff")}" '
                          f'stroke="{color}" stroke-width="2"{dash}/>')

    def icon(self, x, y, name, size=56):
        self.items.append(f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="{icon_uri(name)}"/>')

    def arrow(self, points, color=LINE, dashed=False, label=None, at=None, both=False):
        self.colors.add(color)
        d = "M" + " L".join(f"{x} {y}" for x, y in points)
        m = f"url(#a{color[1:]})"
        self.items.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.5" marker-end="{m}"'
                          + (f' marker-start="{m}"' if both else "") + (' stroke-dasharray="7 5"' if dashed else "") + "/>")
        if label:
            x, y = at
            width = len(label) * 8.1 + 12
            self.items.append(f'<rect x="{x - width / 2}" y="{y - 16}" width="{width}" height="22" rx="4" fill="#fff"/>')
            self.text(x, y, label, 15, color if color != LINE else MUTED, 600, "middle")

    def save(self, name: str):
        marks = "".join(
            f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for c in self.colors)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 {self.top} {self.w} {self.h}">'
               f'<defs>{marks}</defs><rect y="{self.top}" width="{self.w}" height="{self.h}" fill="#fff"/>{"".join(self.items)}</svg>')
        CACHE.mkdir(exist_ok=True)
        IMAGES.mkdir(exist_ok=True)
        page = CACHE / f"{name}.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>body{{margin:0}}svg{{display:block}}</style>{svg}')
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={self.w},{self.h}", f"--screenshot={IMAGES / (name + '.png')}", page.as_uri()],
                       check=True, capture_output=True, timeout=60)
        print(name)
