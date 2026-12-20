#!/usr/bin/env python3
"""Generate the ptmweave marks in docs/assets/brand/. Needs only the standard library.

The frame is the one shared by the PhosKinTime projects: a navy rounded square with two copper angle brackets. The glyph is
this repository's subject: two strands (teal and blue) woven over and under each other through PTM sites (amber, one in
red), the network that ptmweave builds from several sources. The letters are monoline strokes drawn here (no font
outlines); the subtitle is SVG text in the viewer's sans-serif font. All shapes are original work of this project.

Usage:
    python3 tools/build_brand.py [--no-rasters]
Rasters (PNG, ICO) are made from the SVGs with Inkscape when it is on PATH."""
import argparse
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets" / "brand"
NAVY, NAVY_DARK, COPPER = "#1f2a44", "#141c30", "#c4692f"
TEAL, BLUE, AMBER, RED = "#2ec4b6", "#3a8fd6", "#ffbf69", "#e71d36"
NAME = "ptmweave"
SUBTITLE = "PTM networks from public sources, restricted to your data"
FONT = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
# Two strands crossing three times; sites sit where they cross and at the ends.
STRAND_A = "M104 196C170 196 196 316 256 316C316 316 342 196 408 196"
STRAND_B = "M104 316C170 316 196 196 256 196C316 196 342 316 408 316"
SITES = ((104, 196), (104, 316), (256, 196), (256, 316), (408, 196), (408, 316))


def brackets(left, right, top, bottom, depth, width):
    """The two copper angle brackets of the shared frame."""
    mid = (top + bottom) / 2
    d = f"M{left + depth} {top}L{left} {mid:g}L{left + depth} {bottom}M{right - depth} {top}L{right} {mid:g}L{right - depth} {bottom}"
    return f'<path d="{d}" fill="none" stroke="{COPPER}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def mark():
    """The full mark on a 512 x 512 canvas. Strand B passes under strand A at the left crossing and over it at the right."""
    def strand(d, color):     # a navy casing under the colour makes the crossing read as over/under
        return (f'<path d="{d}" fill="none" stroke="{NAVY}" stroke-width="42" stroke-linecap="round"/>'
                f'<path d="{d}" fill="none" stroke="{color}" stroke-width="22" stroke-linecap="round"/>')
    b_right = "M256 196C316 196 342 316 408 316"
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="21" fill="{RED if i == 3 else AMBER}" stroke="{NAVY}" stroke-width="8"/>'
                   for i, (x, y) in enumerate(SITES))
    return (f'<rect width="512" height="512" rx="104" fill="{NAVY}"/>{brackets(38, 474, 168, 344, 30, 18)}'
            f'{strand(STRAND_B, BLUE)}{strand(STRAND_A, TEAL)}{strand(b_right, BLUE)}{dots}')


def favicon():
    """Simplified for 16 px: frame, two crossing strands, one site."""
    return (f'<rect width="64" height="64" rx="14" fill="{NAVY}"/>{brackets(5, 59, 21, 43, 4, 3.5)}'
            f'<path d="M15 24C24 24 26 40 32 40C38 40 40 24 49 24" fill="none" stroke="{TEAL}" stroke-width="5" stroke-linecap="round"/>'
            f'<path d="M15 40C24 40 26 24 32 24C38 24 40 40 49 40" fill="none" stroke="{BLUE}" stroke-width="5" stroke-linecap="round"/>'
            f'<circle cx="32" cy="40" r="5.5" fill="{RED}" stroke="{NAVY}" stroke-width="1.5"/>')


# Monoline glyphs, x-height from y = 58 to the baseline y = 112: (path at pen position x, advance width).
GLYPHS = {
    "p": (lambda x: f"M{x + 6} 58V136M{x + 6} 85a22 27 0 1 1 44 0a22 27 0 1 1 -44 0", 60),
    "t": (lambda x: f"M{x + 14} 40V100q0 12 12 12h8M{x + 2} 60H{x + 32}", 40),
    "m": (lambda x: f"M{x + 6} 58V112M{x + 6} 78q0 -20 18 -20q18 0 18 20V112M{x + 42} 78q0 -20 18 -20q18 0 18 20V112", 86),
    "w": (lambda x: f"M{x + 2} 58L{x + 18} 112L{x + 36} 66L{x + 54} 112L{x + 70} 58", 76),
    "e": (lambda x: f"M{x + 6} 86H{x + 50}q0 -28 -22 -28q-24 0 -24 27q0 27 26 27q14 0 20 -8", 58),
    "a": (lambda x: f"M{x + 48} 58V112M{x + 48} 85a21 27 0 1 0 -42 0a21 27 0 1 0 42 0", 60),
    "v": (lambda x: f"M{x + 2} 58L{x + 26} 112L{x + 50} 58", 54),
}


def letters(text, x, color, width=15):
    """``text`` as stroked glyphs starting at ``x``; returns (svg, advance width)."""
    parts, pen = [], x
    for ch in text:
        draw, advance = GLYPHS[ch]
        parts.append(draw(pen))
        pen += advance
    return (f'<path d="{"".join(parts)}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-linejoin="round"/>'), pen - x


def svg(w, h, body, label):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{label}">{body}</svg>\n'


def lettering(x, ink, accent, sub):
    """Name and subtitle; returns (svg, right edge)."""
    a, wa = letters("ptm", x, ink)
    b, wb = letters("weave", x + wa + 6, accent)
    text = f'<text x="{x + 2}" y="182" font-family="{FONT}" font-size="30" font-weight="600" fill="{sub}">{SUBTITLE}</text>'
    return a + b + text, x + wa + 6 + wb


def wordmark(ink, accent, sub):
    body, right = lettering(196, ink, accent, sub)
    return svg(max(round(right + 12), 196 + 900), 192, f'<g transform="translate(0 6) scale({168 / 512})">{mark()}</g>{body}', f"{NAME}: {SUBTITLE}")


def social():
    """The 1280 x 640 GitHub card: mark above the lettering."""
    body, right = lettering(0, "#f4f6fb", TEAL, "#e8935c")
    scale = 1.0
    return svg(1280, 640, f'<rect width="1280" height="640" fill="{NAVY_DARK}"/><g transform="translate(500 70) scale({280 / 512})">{mark()}</g>'
               f'<g transform="translate({(1280 - right * scale) / 2:.1f} 370) scale({scale})">{body}</g>', f"{NAME}: {SUBTITLE}")


def svgs():
    return {"logo.svg": svg(512, 512, mark(), NAME).replace("<svg ", '<svg width="512" height="512" ', 1),
            "favicon.svg": svg(64, 64, favicon(), NAME).replace("<svg ", '<svg width="64" height="64" ', 1),
            "wordmark-light.svg": wordmark(NAVY, "#12857b", "#a3531f"),
            "wordmark-dark.svg": wordmark("#f4f6fb", TEAL, "#e8935c")}


def rasters():
    inkscape = shutil.which("inkscape")
    if not inkscape:
        print("inkscape not found: logo-512.png, apple-touch-icon.png, favicon.ico, social-preview.png not written")
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "social.svg").write_text(social())

        def png(src, out, w, h):
            subprocess.run([inkscape, str(src), "-w", str(w), "-h", str(h), "-o", str(out)], check=True, capture_output=True)
        png(OUT / "logo.svg", OUT / "logo-512.png", 512, 512)
        png(OUT / "logo.svg", OUT / "apple-touch-icon.png", 180, 180)
        png(tmp / "social.svg", OUT / "social-preview.png", 1280, 640)
        sizes = (16, 32, 48)
        for s in sizes:
            png(OUT / "favicon.svg", tmp / f"{s}.png", s, s)
        data = [(tmp / f"{s}.png").read_bytes() for s in sizes]
    # ICO container with PNG entries
    head, offset = bytearray(struct.pack("<HHH", 0, 1, len(sizes))), 6 + 16 * len(sizes)
    for s, d in zip(sizes, data):
        head += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(d), offset)
        offset += len(d)
    (OUT / "favicon.ico").write_bytes(bytes(head) + b"".join(data))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-rasters", action="store_true", help="write only the SVGs")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in svgs().items():
        (OUT / name).write_text(text)
    if not args.no_rasters:
        rasters()
    print("wrote", ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
