"""Draws tapglass.ico and docs/icon.png. The tap ripple flips color where it crosses the edge of the glass.
Needs Playwright (any Chromium) and Pillow."""
import io
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
R = Path(__file__).resolve().parent.parent
BONE, INK = "#ece6da", "#1b1c1f"

def svg(small):
    if small:  # 16 to 32 px: bigger phone, one thick ring
        tile, phone, tap = (4, 4, 248, 248, 56), (58, 26, 112, 204, 28), (170, 146)
        rings, dot, speaker = [(52, 20)], 24, ""
    else:
        tile, phone, tap = (10, 10, 236, 236, 58), (66, 38, 100, 180, 25), (166, 146)
        rings, dot = [(33, 9), (54, 7)], 16
        speaker = f'<rect x="102" y="51" width="28" height="7" rx="3.5" fill="{BONE}" opacity=".55"/>'
    box = lambda b, more: f'<rect x="{b[0]}" y="{b[1]}" width="{b[2]}" height="{b[3]}" rx="{b[4]}" {more}/>'
    ripple = lambda c: f'<circle cx="{tap[0]}" cy="{tap[1]}" r="{dot}" fill="{c}"/>' + "".join(
        f'<circle cx="{tap[0]}" cy="{tap[1]}" r="{r}" fill="none" stroke="{c}" stroke-width="{w}"/>' for r, w in rings)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
<defs><clipPath id="g">{box(phone, "")}</clipPath><clipPath id="t">{box(tile, "")}</clipPath></defs>
{box(tile, f'fill="{BONE}"')}<g clip-path="url(#t)">{ripple(INK)}</g>
{box(phone, f'fill="{INK}"')}{speaker}<g clip-path="url(#g)">{ripple(BONE)}</g></svg>'''

sizes, out = [16, 20, 24, 32, 40, 48, 64, 128, 256], []
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page()
    def shot(n, small):
        page.set_viewport_size({"width": n, "height": n})
        page.set_content(f'<style>body{{margin:0}}svg{{display:block;width:{n}px;height:{n}px}}</style>{svg(small)}')
        return Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
    out = [shot(n, n <= 32) for n in sizes]
    shot(512, False).save(R / "docs/icon.png")
    b.close()
(R / "icon/tapglass.svg").write_text(svg(False), encoding="utf-8")
out[-1].save(R / "app/tapglass.ico", sizes=[(n, n) for n in sizes], append_images=out[:-1])
sheet = Image.new("RGB", (900, 300), "#202020"); sheet.paste("#f3f3f3", (450, 0, 900, 300))
for x0 in (10, 460):
    x = x0
    for im in (out[8], out[5], out[3], out[2], out[0]):
        if x + im.width <= x0 + 440: sheet.paste(im, (x, 20), im); x += im.width + 14
sheet.save(R / "icon/preview.png")
