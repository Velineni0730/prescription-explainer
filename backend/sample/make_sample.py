# Draws the invented demo prescription (needs Pillow; only to regenerate sample.png).
import json, pathlib
from PIL import Image, ImageDraw, ImageFont
d = pathlib.Path(__file__).parent
text = json.loads((d / "demo.json").read_text("utf-8"))["transcript"]
img = Image.new("RGB", (900, 620), "white"); g = ImageDraw.Draw(img)
try: f = ImageFont.truetype("DejaVuSans.ttf", 24)
except OSError: f = ImageFont.load_default()
g.text((40, 25), "SAMPLE - NOT A REAL PRESCRIPTION", fill="red", font=f)
for i, line in enumerate(text.splitlines()):
    g.text((40, 85 + i * 42), line, fill="black", font=f)
img.save(d / "sample.png")
