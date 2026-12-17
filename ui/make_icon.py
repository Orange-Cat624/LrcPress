# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out = Path(__file__).resolve().parent / "app.ico"
size = 256
scale = 4
s = size * scale
img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

def rounded(box, radius, fill=None, outline=None, width=1):
    d.rounded_rectangle([v * scale for v in box], radius=radius * scale,
                        fill=fill, outline=outline, width=width * scale)

# Ink-plum tile with a warm edge and an LrcPress "L" press mark.
rounded((8, 8, 248, 248), 57, fill="#1a1124", outline="#4e3a5f", width=1)
rounded((23, 23, 233, 233), 45, fill=None, outline="#f3a05c", width=2)
d.ellipse([196 * scale, 180 * scale, 222 * scale, 206 * scale], fill="#f3a05c")

font = None
for candidate in (r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\bahnschrift.ttf"):
    try:
        font = ImageFont.truetype(candidate, 172 * scale)
        break
    except OSError:
        continue
if font is None:
    raise SystemExit("No suitable font found for the LrcPress mark")
text = "L"
box = d.textbbox((0, 0), text, font=font)
w, h = box[2] - box[0], box[3] - box[1]
d.text(((s - w) / 2 - box[0], (s - h) / 2 - box[1] - 7 * scale), text, font=font, fill="#f6efe7")

# Downsample and emit a proper multi-size Windows icon.
base = img.resize((size, size), Image.Resampling.LANCZOS)
base.save(out, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
base.save(out.with_name("app-icon.png"))
print(out, out.stat().st_size)
