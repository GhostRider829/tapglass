"""Runs UxPlay and turns its two forwarded streams into what Tapglass already understands.

UxPlay (GPLv3, https://github.com/FDH2/UxPlay) does the AirPlay part: pairing, decryption of
picture and sound. It is started with
  -vrtp "rtph264pay config-interval=1 aggregate-mode=zero-latency ! udpsink host=127.0.0.1 port=V"
  -artp "pt=96 ! udpsink host=127.0.0.1 port=A"
so it renders nothing itself. Here the picture goes to harness.screen.Screen (the same object
the Bluetooth touch code reads the phone's size from) and the sound goes to sound.Speaker.
Lines UxPlay prints are turned into the lines the Tapglass window already watches for.
"""
import asyncio, contextlib, os, re, secrets, socket, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "harness"))
import rtp
from screen import Codec, Unit
from sound import Speaker, say

HERE = Path(__file__).resolve().parent


def find_uxplay():
    for p in (os.environ.get("TAPGLASS_UXPLAY"), HERE / "uxplay" / "uxplay.exe",
              HERE.parent / "uxplay" / "uxplay.exe"):
        if p and Path(p).is_file():
            return Path(p)
    raise RuntimeError("uxplay.exe is missing. Reinstall Tapglass.")


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Video(asyncio.DatagramProtocol):
    def __init__(self, screen):
        self.screen, self.depay, self.units = screen, rtp.H264Depay(), 0

    def datagram_received(self, data, addr):
        for unit, key in self.depay.feed(data):
            self.units += 1
            self.screen.video(Unit(Codec.H264, unit, key))


class Audio(asyncio.DatagramProtocol):
    def __init__(self, speaker):
        self.speaker, self.on, self.packets = speaker, True, 0

    def datagram_received(self, data, addr):
        pcm = rtp.l16_to_pcm(data)
        if pcm and self.on:
            self.packets += 1
            self.speaker.play(pcm)
            if self.packets == 1:
                say("playing")


class UxPlay:
    def __init__(self, screen, name, uxplay=None, extra=()):
        self.screen, self.name, self.exe, self.extra = screen, name, uxplay or find_uxplay(), list(extra)
        self.pin = str(secrets.randbelow(9000) + 1000)
        self.speaker = Speaker()
        self.audio = Audio(self.speaker)
        self.proc = None
        self.transports = []

    def sound(self, on):
        self.audio.on = on
        if not on:
            self.speaker.close()

    async def start(self):
        loop = asyncio.get_running_loop()
        vport, aport = free_udp_port(), free_udp_port()
        for factory, port in ((lambda: Video(self.screen), vport), (lambda: self.audio, aport)):
            t, _ = await loop.create_datagram_endpoint(factory, local_addr=("127.0.0.1", port))
            self.transports.append(t)
        args = [str(self.exe), "-n", self.name, "-nh", "-p", "7000", "-pin", self.pin,
                "-vrtp", f"rtph264pay config-interval=1 aggregate-mode=zero-latency ! udpsink host=127.0.0.1 port={vport}",
                "-artp", f"pt=96 ! udpsink host=127.0.0.1 port={aport}", *self.extra]
        plugins = self.exe.parent / "gst-plugins"
        env = {**os.environ, "PATH": str(self.exe.parent) + os.pathsep + os.environ["PATH"],
               # only the plugins we ship; never a GStreamer installed elsewhere on the PC
               "GST_PLUGIN_SYSTEM_PATH_1_0": "", "GST_PLUGIN_PATH": str(plugins), "GST_REGISTRY_FORK": "no"}
        self.proc = await asyncio.create_subprocess_exec(
            *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=str(self.exe.parent), env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        self.transports.append(self)

    async def lines(self):
        """UxPlay's output, one line at a time. Ends when UxPlay stops."""
        async for raw in self.proc.stdout:
            yield raw.decode("utf-8", "replace").strip()

    def close(self):  # also called through self.transports
        if self.proc and self.proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self.proc.kill()
        self.speaker.close()

    async def stop(self):
        for t in self.transports:
            t.close()
        await asyncio.sleep(0)
