"""Assemble the PNG frames from tools/record_demo.mjs into docs/assets/demo.gif."""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
frames_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs/animations/media/demo-frames"
paths = sorted(frames_dir.glob("*.png"))
if not paths:
    sys.exit(f"no frames in {frames_dir}")
frames = []
for p in paths:
    im = Image.open(p).convert("RGB")
    im = im.resize((960, round(im.height * 960 / im.width)), Image.LANCZOS)
    frames.append(im.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
out = ROOT / "docs/assets/demo.gif"
frames[0].save(out, save_all=True, append_images=frames[1:], duration=420, loop=0, optimize=True)
print(f"{out.relative_to(ROOT)}: {len(frames)} frames, {out.stat().st_size / 1024:.0f} KB")
