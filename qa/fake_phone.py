"""A pretend iPhone behind the REAL phone-harness session API: real video path, real touch checks,
input reports are recorded instead of sent over Bluetooth. Args: seconds. Uses LOCALAPPDATA."""
import asyncio, json, os, sys, time
from fractions import Fraction
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app" / "harness"))
import av
from PIL import Image, ImageDraw, ImageFont
from types import SimpleNamespace
from screen import Codec, Screen
from phone_ops import Phone
from tool_access import Access
LOG = Path(os.environ["LOCALAPPDATA"]) / "reports.jsonl"
class Device:
    touch = True; active_id = "p"
    def clients(self): return {1: {"p"}, 2: {"p"}, 4: {"p"}}
    async def send(self, rid, report):
        with LOG.open("a") as f: f.write(json.dumps([round(time.time(), 3), rid, bytes(report).hex()]) + "\n")
        await asyncio.sleep(.008)
async def main():
    LOG.unlink(missing_ok=True)
    screen = Screen(); access = Access(Phone(Device(), screen))
    await access.enable(wait_for_video=True)
    await asyncio.sleep(1.5)
    enc = av.CodecContext.create("libx264", "w"); enc.width, enc.height = 498, 1080
    enc.pix_fmt = "yuv420p"; enc.time_base = Fraction(1, 60); enc.options = {"preset": "ultrafast", "tune": "zerolatency"}; enc.gop_size = 600
    font = ImageFont.load_default(54); end = time.time() + float(sys.argv[1]); n = 0; start = time.time()
    while time.time() < end:
        im = Image.new("RGB", (498, 1080), "#33475b"); d = ImageDraw.Draw(im)
        for i in range(24):
            x, y = 42 + i % 4 * 112, 130 + i // 4 * 130
            d.rounded_rectangle((x, y, x + 78, y + 78), 18, fill=["#e8e4da", "#b9c4bd", "#d9b99b", "#8fa3b5"][i * 7 % 4])
        d.text((130, 40), f"{n // 30:03d}.{n % 30:02d}", fill="white", font=font)
        d.rounded_rectangle((24, 950, 474, 1050), 34, fill="#50657a")
        f = av.VideoFrame.from_image(im).reformat(format="yuv420p"); f.pts = n; n += 1
        for p in enc.encode(f):
            screen.video(SimpleNamespace(keyframe=p.is_keyframe, codec=Codec.H264, data=bytes(p)))
        if n == 1: access.publish(); print("published", flush=True)
        with LOG.with_name("sent.txt").open("a") as f: f.write(f"{time.time()}\n")
        await asyncio.sleep(max(0.001, start + n / 30 - time.time()))
    await access.close()
asyncio.run(main())
