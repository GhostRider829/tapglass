"""Feeds app/uxplay_feed.py's UDP side with a synthetic stream shaped like UxPlay's -vrtp/-artp output.

Needs GStreamer on PATH (gst-launch-1.0) and PyAV. Run: python test_feed_synth.py
Checks: video arrives, decodes at 1170x2532-like size, keyframes seen; sound arrives as 16 bit PCM.
"""
import asyncio, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "app"))
sys.path.insert(0, str(Path(__file__).parent / "app" / "harness"))
import array
from screen import Screen
import uxplay_feed

GST = os.environ.get("GST", "gst-launch-1.0")

class FakeSpeaker:
    def __init__(self): self.chunks = []
    def play(self, pcm): self.chunks.append(pcm)
    def close(self): pass

async def main():
    enc = os.environ.get("ENC", "openh264enc")
    vp, ap = uxplay_feed.free_udp_port(), uxplay_feed.free_udp_port()
    screen, spk = Screen(), FakeSpeaker()
    audio = uxplay_feed.Audio(spk); video = uxplay_feed.Video(screen)
    loop = asyncio.get_running_loop()
    await loop.create_datagram_endpoint(lambda: video, local_addr=("127.0.0.1", vp))
    await loop.create_datagram_endpoint(lambda: audio, local_addr=("127.0.0.1", ap))
    v = subprocess.Popen([GST, "-q", "videotestsrc", "is-live=true", "!",
        "video/x-raw,width=390,height=844,framerate=30/1", "!", "videoconvert", "!", enc, "!", "h264parse", "!",
        "rtph264pay", "config-interval=1", "aggregate-mode=zero-latency", "!", "udpsink", "host=127.0.0.1", f"port={vp}"])
    a = subprocess.Popen([GST, "-q", "audiotestsrc", "is-live=true", "freq=440", "!",
        "audio/x-raw,format=S16BE,rate=44100,channels=2", "!", "rtpL16pay", "pt=96", "!",
        "udpsink", "host=127.0.0.1", f"port={ap}"])
    await asyncio.sleep(6)
    v.kill(); a.kill()
    print("video units", video.units, "decoded", screen.count, "lost", video.depay.lost, "size", screen.status())
    pcm = array.array("h"); pcm.frombytes(b"".join(spk.chunks))
    peak = max(map(abs, pcm)) if pcm else 0
    print("audio packets", audio.packets, "samples", len(pcm), "peak", peak)
    assert screen.count > 30 and screen.frame.width == 390 and screen.frame.height == 844
    assert len(pcm) > 44100 * 2 * 3 and peak > 1000
    print("synthetic feed: ok")

asyncio.run(main())
